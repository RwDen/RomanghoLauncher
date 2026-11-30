import argparse,base64,datetime as dt,hashlib,json,logging,os,re,sqlite3,threading,time,urllib.parse,urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from contextlib import closing
from archive import KST,START,connect,scan,backup

def event_page(con,day,after,epoch):
    position=0
    reset=False
    if after:
        match=re.fullmatch(r'v2:([0-9a-f]{32}):(\d{4}-\d{2}-\d{2}):(\d{1,19})',after)
        if match:
            position=int(match[3])
            reset=match[1]!=epoch or match[2]!=day or position>2**63-1
        elif re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+09:00\|[a-f0-9]{64}',after):
            reset=True
        else:
            raise ValueError('cursor')
    if reset:
        position=0
    rows=[dict(row) for row in con.execute("""SELECT a.seq,e.id,e.at,e.kind,e.uuid,e.name,e.text
        FROM arrival a JOIN events e ON e.id=a.event_id
        WHERE a.day=? AND a.seq>? ORDER BY a.seq LIMIT 201""",(day,position))]
    page=rows[:200]
    for row in page:
        position=row.pop('seq')
    return {'events':page,'more':len(rows)>200,'reset':reset,'cursor':f'v2:{epoch}:{day}:{position}'}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--server',required=True);ap.add_argument('--data',required=True);ap.add_argument('--port',type=int,default=18764);ap.add_argument('--once',action='store_true');args=ap.parse_args()
    root=Path(args.data);root.mkdir(parents=True,exist_ok=True);db=root/'archive.sqlite3'
    c=connect(db);scan(Path(args.server),c)
    if args.once:
        print(json.dumps({'counts':[dict(r) for r in c.execute('SELECT day,kind,count(*) count FROM events GROUP BY day,kind')],'omissions':[dict(r) for r in c.execute('SELECT reason,count(*) count FROM omissions GROUP BY reason')]},ensure_ascii=False));return
    c.close()
    epoch=os.urandom(16).hex()  # A restored DB is reopened by restarting this service.
    state={'error':False};lock=threading.Lock()
    def collector():
        conn=connect(db);last_backup=0
        while True:
            try:
                scan(Path(args.server),conn);state['error']=False
                if time.time()-last_backup>3600:
                    # Two independent, validated rotating backups; archive itself
                    # is outside the game world and release rollback directories.
                    slot=int(time.time()//3600)%2
                    backup(conn,root/'backups'/f'archive-{slot}.sqlite3');last_backup=time.time()
            except Exception as e:
                state['error']=True;logging.error('collection failed: %s',type(e).__name__)
            time.sleep(5)
    threading.Thread(target=collector,daemon=True).start()
    def readonly():
        con=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=5);con.row_factory=sqlite3.Row;return con
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def reply(self,status,payload,ctype='application/json; charset=utf-8'):
            body=payload if isinstance(payload,bytes) else json.dumps(payload,ensure_ascii=False).encode()
            self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Robots-Tag','noindex, nofollow, noarchive');self.send_header('Cache-Control','public, max-age=300' if ctype=='image/png' else 'no-store');self.end_headers();self.wfile.write(body)
        def do_POST(self):self.reply(405,{'error':'read_only'})
        do_PUT=do_DELETE=do_PATCH=do_POST
        def do_GET(self):
            try:
                u=urllib.parse.urlsplit(self.path)
                if u.path=='/health':return self.reply(200 if not state['error'] else 503,{'ok':not state['error']})
                if u.path=='/events':
                    q=urllib.parse.parse_qs(u.query);day=q.get('date',[dt.datetime.now(KST).date().isoformat()])[0];date=dt.date.fromisoformat(day)
                    if date.isoformat()!=day or day<START or date>dt.datetime.now(KST).date():raise ValueError()
                    after=q.get('after',[''])[0]
                    with closing(readonly()) as con:
                        page=event_page(con,day,after,epoch)
                        last=con.execute("SELECT value FROM meta WHERE key='lastScan'").fetchone()
                    return self.reply(200,{**page,'date':day,'today':dt.datetime.now(KST).date().isoformat(),'start':START,'lastScan':last[0] if last else None,'healthy':not state['error']})
                m=re.fullmatch(r'/skin/([a-f0-9-]{36})\.png',u.path)
                if m:
                    ident=m[1]
                    with closing(readonly()) as con:
                        if not con.execute('SELECT 1 FROM events WHERE uuid=? LIMIT 1',(ident,)).fetchone():return self.reply(404,{'error':'not_found'})
                    skins=root/'skins';skins.mkdir(exist_ok=True);p=skins/(ident+'.png')
                    if not p.exists() or time.time()-p.stat().st_mtime>86400:
                        with lock:
                            try:
                                url='https://sessionserver.mojang.com/session/minecraft/profile/'+ident.replace('-','')
                                with urllib.request.urlopen(url,timeout=5) as resp:profile=json.loads(resp.read(65536))
                                prop=next(x['value'] for x in profile['properties'] if x['name']=='textures')
                                skin=json.loads(base64.b64decode(prop))['textures']['SKIN']['url']
                                match=re.fullmatch(r'https?://textures\.minecraft\.net/texture/([a-f0-9]+)',skin)
                                if not match:raise ValueError('skin_host')
                                with urllib.request.urlopen('https://textures.minecraft.net/texture/'+match[1],timeout=5) as resp:png=resp.read(1048577)
                                if len(png)>1048576 or not png.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('skin_format')
                                temp=p.with_suffix('.tmp');temp.write_bytes(png);temp.replace(p)
                            except Exception:
                                if not p.exists():return self.reply(503,{'error':'skin_unavailable'})
                    return self.reply(200,p.read_bytes(),'image/png')
                return self.reply(404,{'error':'not_found'})
            except (ValueError,IndexError):self.reply(400,{'error':'invalid_request'})
            except Exception:self.reply(503,{'error':'temporarily_unavailable'})
    ThreadingHTTPServer(('127.0.0.1',args.port),Handler).serve_forever()
if __name__=='__main__':main()
