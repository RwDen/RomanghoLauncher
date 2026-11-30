"""RomangLog: allowlisted public events, independent durable archive.

No write HTTP API. The collector has filesystem authority; web connections are
read-only. Raw log lines and authentication/IP records never enter this database.
"""
import datetime as dt
import gzip
import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path

KST=dt.timezone(dt.timedelta(hours=9))
START='2026-11-29'
LINE=re.compile(r'^\[(\d{2}:\d{2}:\d{2})\] \[Server thread/INFO\]: (.*)$')
UUID=r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
EVENT_NAMES={'weather_child':'날씨의 아이','death_note':'사신의 노트','chicken_rain':'닭벼락','burger_drop':'버거 뿌리기','wind_blessing':'바람의 가호','turtle_curse':'거북이의 저주','mary_call':'메리 씨의 전화','giant':'거인화','domain':'영역전개','unlimited_void':'영역전개: 무량공처','absolute_zero':'영역전개: 절대영도','kitchen':'영역전개: 복마어주방','prize':'1등상','shrink':'축소광선','dance':'댄스 파티','documentary':'인간극장','nyan_delivery':'냥캣배송'}
EVENT_NAMES.update({'meteor_shower':'종말이 다가온다','chunk8':'8번 청크'})
# Only messages emitted by vanilla player death broadcast; no substring matching.
DEATH=re.compile(r'^(?:was (?:slain|shot|fireballed|pummeled|killed|impaled|blown up|squashed|poked|pricked|skewered).*|drowned.*|blew up.*|hit the ground too hard.*|fell (?:from|off|out of|into|too far|to).*|went up in flames.*|burned to death.*|tried to swim in lava.*|starved to death.*|suffocated in a wall.*|froze to death.*|withered away.*|was struck by lightning.*|experienced kinetic energy.*|discovered the floor was lava.*|didn.t want to live in the same world as .*|walked into .*|died.*)$')

def connect(path):
    c=sqlite3.connect(path,timeout=10)
    c.row_factory=sqlite3.Row
    c.execute('PRAGMA journal_mode=WAL');c.execute('PRAGMA synchronous=FULL')
    c.executescript('''CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, day TEXT NOT NULL, at TEXT NOT NULL, kind TEXT NOT NULL, uuid TEXT, name TEXT NOT NULL, text TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS chronology ON events(day,at,id);
    CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY, digest TEXT NOT NULL, lines INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS aliases(name TEXT,uuid TEXT,PRIMARY KEY(name,uuid));
    CREATE TABLE IF NOT EXISTS omissions(id TEXT PRIMARY KEY,reason TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS file_cache(path TEXT PRIMARY KEY,signature TEXT NOT NULL);''')
    # DDL, historical positions and the insert trigger become visible together.
    with c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='arrival'").fetchone():
            c.execute('CREATE TABLE arrival(seq INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, event_id TEXT NOT NULL UNIQUE REFERENCES events(id))')
            c.execute('CREATE INDEX arrival_day ON arrival(day,seq)')
            c.execute('INSERT INTO arrival(day,event_id) SELECT day,id FROM events ORDER BY rowid')
            c.execute("""CREATE TRIGGER record_arrival AFTER INSERT ON events BEGIN
                INSERT INTO arrival(day,event_id) VALUES(NEW.day,NEW.id); END""")
            c.execute('CREATE TABLE segments(day TEXT, slot INTEGER, source TEXT UNIQUE NOT NULL, PRIMARY KEY(day,slot))')
            # Bind historical source IDs to rotated filenames on the first pass.
            c.execute('DELETE FROM file_cache')
    return c

def load_names(server,c):
    # Public identity only. Never copy full player profiles or cache records.
    names={}
    for row in json.loads((server/'usercache.json').read_text(encoding='utf-8')):
        names.setdefault(row['name'],set()).add(str(uuid.UUID(row['uuid'])))
    profiles=json.loads((server/'world/romangho-profile/profiles.json').read_text(encoding='utf-8'))['players']
    for ident,name in profiles.items(): names.setdefault(name,set()).add(str(uuid.UUID(ident)))
    for name,ids in names.items():
        for ident in ids:c.execute('INSERT OR IGNORE INTO aliases VALUES (?,?)',(name,ident))
    for row in c.execute('SELECT * FROM aliases'):names.setdefault(row['name'],set()).add(row['uuid'])
    return names,profiles

def parse(message,names,profiles):
    m=re.fullmatch(r'<([^<>]+)> (.*)',message)
    if m: kind,name,text='chat',m[1],m[2]
    else:
        m=re.fullmatch(r'(.+) (joined|left) the game',message)
        if m:kind,name,text=('join' if m[2]=='joined' else 'leave'),m[1],''
        else:
            m=re.fullmatch(r'(.+) has (?:made the advancement|completed the challenge|reached the goal) \[(.*)\]',message)
            if m:kind,name,text='advancement',m[1],m[2]
            else:
                m=re.fullmatch(r'run=('+UUID+r') target=('+UUID+r') event=([a-z_]+) source=(?:FIELD|ADMIN|NORMAL) caller=[^\r\n]* stage=start spawned=\d+',message)
                if m:
                    if m[3] not in EVENT_NAMES:return None,'unknown_anomaly'
                    return ('anomaly',m[2],profiles.get(m[2],'이름 미확인'),EVENT_NAMES[m[3]]),None
                match=next(((name,message[len(name)+1:]) for name in sorted(names,key=len,reverse=True) if message.startswith(name+' ') and DEATH.fullmatch(message[len(name)+1:])),None)
                if not match:return None,None
                kind,name,text='death',match[0],match[1]
    ids=names.get(name,set())
    if len(ids)!=1:return None,'unresolved_identity'
    if len(text)>4096:return None,'oversize_public_event'
    return (kind,next(iter(ids)),name,text),None

def scan(server,c,now=None):
    now=now or dt.datetime.now(KST)
    files=[]
    for p in (server/'logs').iterdir():
        m=re.fullmatch(r'(\d{4}-\d{2}-\d{2})-(\d+)\.log\.gz',p.name)
        if m and m[1]>=START:files.append((m[1],int(m[2]),p))
        elif p.name=='latest.log':files.append((dt.datetime.fromtimestamp(p.stat().st_mtime,KST).date().isoformat(),999999,p))
    with c:
        names,profiles=load_names(server,c)
        count=0
        slots={}
        for record in c.execute('SELECT path FROM file_cache'):
            rotated=re.fullmatch(r'(\d{4}-\d{2}-\d{2})-(\d+)\.log\.gz',record[0])
            if rotated:
                slots[rotated[1]]=max(slots.get(rotated[1],0),int(rotated[2]))
        for day,number,p in sorted(files):
            if p.name!='latest.log':
                slots[day]=max(slots.get(day,0),number)
            if day<START:continue
            st=p.stat();signature=f'{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}'
            if p.name=='latest.log' and dt.datetime.fromtimestamp(st.st_mtime,KST).date().isoformat()!=day:
                raise ValueError('rotation_in_progress')
            slot=slots.get(day,0)+1 if p.name=='latest.log' else number
            signature+=f':{slot}'
            cached=c.execute('SELECT signature FROM file_cache WHERE path=?',(p.name,)).fetchone()
            if cached and cached[0]==signature:continue
            raw=gzip.open(p,'rb').read() if p.suffix=='.gz' else p.read_bytes()
            if p.stat().st_ino!=st.st_ino:
                raise ValueError('rotation_in_progress')
            # An unfinished UTF-8 line is retried next pass, not guessed or replaced.
            raw=raw[:raw.rfind(b'\n')+1]
            lines=raw.decode('utf-8').splitlines()
            if not lines:continue
            # latest becomes the next dated Log4j segment on rotation.
            bound=c.execute('SELECT source FROM segments WHERE day=? AND slot=?',(day,slot)).fetchone()
            if bound:
                sid=bound[0]
            else:
                legacy=hashlib.sha256((day+'\n'+lines[0]).encode()).hexdigest()
                old_prefix=c.execute('SELECT lines,digest FROM sources WHERE id=?',(legacy,)).fetchone()
                claimed=c.execute('SELECT 1 FROM segments WHERE source=?',(legacy,)).fetchone()
                if not claimed and (not old_prefix or hashlib.sha256('\n'.join(lines[:old_prefix[0]]).encode()).hexdigest()==old_prefix[1]):
                    sid=legacy
                else:
                    sid=hashlib.sha256(f'segment:{day}:{slot}'.encode()).hexdigest()
                c.execute('INSERT INTO segments VALUES (?,?,?)',(day,slot,sid))
            old=c.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
            if old:
                prefix='\n'.join(lines[:old['lines']]).encode()
                if len(lines)<old['lines'] or hashlib.sha256(prefix).hexdigest()!=old['digest']:
                    raise ValueError('log_source_rewritten_or_collision:'+sid)
                begin=old['lines']
            else:begin=0
            previous='00:00:00'; unresolved=False
            for index,line in enumerate(lines):
                stamp=re.match(r'^\[(\d\d:\d\d:\d\d)\]',line)
                if stamp:
                    # Normal minor thread ordering is fine, midnight rollover is
                    # not: this installation rotates at midnight. Never infer.
                    if previous>'23:00:00' and stamp[1]<'01:00:00':raise ValueError('unverified_midnight_boundary')
                    previous=stamp[1]
                if index<begin:continue
                m=LINE.fullmatch(line)
                if not m:continue
                event,reason=parse(m[2],names,profiles)
                eid=hashlib.sha256((sid+':'+str(index)).encode()).hexdigest()
                if reason:
                    c.execute('INSERT OR IGNORE INTO omissions VALUES (?,?)',(eid,reason));unresolved=True
                if not event:continue
                c.execute('DELETE FROM omissions WHERE id=?',(eid,))
                kind,ident,name,text=event
                at=day+'T'+m[1]+'+09:00'
                dt.datetime.fromisoformat(at) # validate timestamp
                c.execute('INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?)',(eid,day,at,kind,ident,name,text));count+=1
            digest=hashlib.sha256('\n'.join(lines).encode()).hexdigest()
            if not unresolved:
                c.execute('INSERT OR REPLACE INTO sources VALUES (?,?,?)',(sid,digest,len(lines)))
                c.execute('INSERT OR REPLACE INTO file_cache VALUES (?,?)',(p.name,signature))
        archived_now={p.name for p in (server/'logs').iterdir() if re.fullmatch(r'\d{4}-\d{2}-\d{2}-\d+\.log\.gz',p.name) and p.name[:10]>=START}
        if archived_now!={p.name for _,_,p in files if p.suffix=='.gz'}:
            raise ValueError('rotation_in_progress')
        c.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',('lastScan',now.isoformat()))
        return count

def read_day(c,day):
    date=dt.date.fromisoformat(day)
    if date.isoformat()!=day or day<START or date>dt.datetime.now(KST).date():raise ValueError('date')
    rows=[dict(r) for r in c.execute('SELECT * FROM events WHERE day=? ORDER BY at,id',(day,))]
    return rows

def backup(c,path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    with closing(sqlite3.connect(tmp)) as dest:
        c.backup(dest)
        if dest.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('backup_integrity')
    tmp.replace(path)
