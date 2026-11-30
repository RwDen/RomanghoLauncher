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
        for day,_,p in sorted(files):
            if day<START:continue
            st=p.stat();signature=f'{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}'
            cached=c.execute('SELECT signature FROM file_cache WHERE path=?',(p.name,)).fetchone()
            if cached and cached[0]==signature:continue
            raw=gzip.open(p,'rb').read() if p.suffix=='.gz' else p.read_bytes()
            # An unfinished UTF-8 line is retried next pass, not guessed or replaced.
            raw=raw[:raw.rfind(b'\n')+1]
            lines=raw.decode('utf-8').splitlines()
            if not lines:continue
            # Log4j daily rotation preserves the first line and order. Restart
            # segments have distinct first timestamps; conflicts fail closed.
            sid=hashlib.sha256((day+'\n'+lines[0]).encode()).hexdigest()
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
