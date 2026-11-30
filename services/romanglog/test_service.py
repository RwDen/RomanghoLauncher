import json,tempfile,subprocess,sys,time,urllib.request,urllib.error,datetime as dt,socket
from pathlib import Path
from archive import KST
U='36daf02c-0b99-43c0-abcc-a395e4eca6b7'
def main():
 with tempfile.TemporaryDirectory() as tmp:
  r=Path(tmp);server=r/'server';(server/'logs').mkdir(parents=True);(server/'world/romangho-profile').mkdir(parents=True)
  (server/'usercache.json').write_text(json.dumps([{'name':'Test','uuid':U}]))
  (server/'world/romangho-profile/profiles.json').write_text(json.dumps({'players':{U:'시험'}}))
  day=dt.datetime.now(KST).date().isoformat();log=server/'logs/latest.log';log.write_text('[00:00:00] [Server thread/INFO]: <시험> start\n',encoding='utf-8')
  with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
  command=[sys.executable,str(Path(__file__).parent/'service.py'),'--server',str(server),'--data',str(r/'data'),'--port',str(port)]
  def get(path):
   with urllib.request.urlopen(f'http://127.0.0.1:{port}'+path,timeout=5) as resp:return json.load(resp)
  def start():
   p=subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   for _ in range(100):
    try:get('/health');return p
    except Exception:time.sleep(.1)
   p.terminate();p.wait();raise AssertionError('start failure')
  p=start()
  try:
   assert len(get('/events?date='+day)['events'])==1
   with log.open('a',encoding='utf-8') as f:
    for i in range(230):f.write(f'[00:01:{i%60:02d}] [Server thread/INFO]: <시험> message {i}\n')
   time.sleep(5.5)
   first=get('/events?date='+day);assert len(first['events'])==200 and first['more']
   after=urllib.parse.quote(first['cursor'],safe='');second=get('/events?date='+day+'&after='+after)
   assert len(second['events'])==31 and not second['more'];assert not(set(e['id'] for e in first['events'])&set(e['id'] for e in second['events']))
   for path in ['/events?date=2026-11-28','/events?date=bad','/events?after=bad','/private','/skin/00000000-0000-0000-0000-000000000000.png']:
    try:get(path);raise AssertionError(path)
    except urllib.error.HTTPError as e:assert e.code in (400,404)
   try:urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}/events',data=b'forged'));raise AssertionError('write allowed')
   except urllib.error.HTTPError as e:assert e.code==405
  finally:p.terminate();p.wait()
  p=start()
  try:assert len(get('/events?date='+day)['events'])==200
  finally:p.terminate();p.wait()
  print(json.dumps({'http_readonly':True,'pagination':231,'duplicates':0,'collector_new_event':True,'restart_persistence':True,'invalid_requests_rejected':True,'production_test_records':0}))
if __name__=='__main__':main()
