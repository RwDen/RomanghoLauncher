import datetime as dt,gzip,json,sqlite3,tempfile,unittest
from pathlib import Path
from archive import connect,scan,parse,backup,KST
U='36daf02c-0b99-43c0-abcc-a395e4eca6b7'
class ArchiveTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.r=Path(self.t.name);(self.r/'logs').mkdir();(self.r/'world/romangho-profile').mkdir(parents=True)
  (self.r/'usercache.json').write_text(json.dumps([{'uuid':U,'name':'Account'}]));(self.r/'world/romangho-profile/profiles.json').write_text(json.dumps({'players':{U:'시험'}}))
  self.c=connect(self.r/'db.sqlite3')
 def tearDown(self):self.c.close();self.t.cleanup()
 def put(self,name,lines):
  data=('\n'.join(lines)+'\n').encode();p=self.r/'logs'/name
  if name.endswith('.gz'):
   with gzip.open(p,'wb') as f:f.write(data)
  else:p.write_bytes(data)
 def rows(self):return self.c.execute('SELECT * FROM events').fetchall()
 def test_private_and_xss_and_duplicates(self):
  self.put('2026-11-29-1.log.gz',['[00:01:00] [Server thread/INFO]: <시험> <script>alert(1)</script>','[00:01:00] [Server thread/INFO]: <시험> <script>alert(1)</script>','[00:01:01] [Server thread/INFO]: Account[/1.2.3.4:1] logged in with entity id 1','[00:01:02] [Server thread/INFO]: [Account: /msg secret]'])
  scan(self.r,self.c);scan(self.r,self.c);self.assertEqual(len(self.rows()),2);self.assertEqual(self.rows()[0]['text'],'<script>alert(1)</script>')
 def test_rotation_restart_and_partial_line(self):
  lines=['[01:00:00] [Server thread/INFO]: <시험> one','[01:00:01] [Server thread/INFO]: 시험 joined the game'];self.put('latest.log',lines);scan(self.r,self.c)
  day=dt.datetime.now(KST).date().isoformat();self.put(day+'-1.log.gz',lines);(self.r/'logs/latest.log').unlink();scan(self.r,self.c);self.assertEqual(len(self.rows()),2)
  self.c.close();self.c=connect(self.r/'db.sqlite3');scan(self.r,self.c);self.assertEqual(len(self.rows()),2)
  self.put('latest.log',['[02:00:00] [Server thread/INFO]: <시험> two']);p=self.r/'logs/latest.log';p.write_bytes(p.read_bytes()+b'[02:01:00] [Server thread/INFO]: <');scan(self.r,self.c);self.assertEqual(len(self.rows()),3)
 def test_identical_rotated_segments_and_nickname_change(self):
  day=dt.datetime.now(KST).date().isoformat()
  lines=['[08:00:00] [Server thread/INFO]: <시험> repeated']
  self.put('latest.log',lines);scan(self.r,self.c)
  self.put(day+'-1.log.gz',lines);self.put('latest.log',lines);scan(self.r,self.c)
  self.put(day+'-2.log.gz',lines);(self.r/'logs/latest.log').unlink()
  (self.r/'world/romangho-profile/profiles.json').write_text(json.dumps({'players':{U:'다른이름'}}))
  self.put('latest.log',['[08:00:01] [Server thread/INFO]: <다른이름> hello'])
  scan(self.r,self.c);scan(self.r,self.c)
  rows=self.rows()
  self.assertEqual([row['name'] for row in rows],['시험','시험','다른이름'])
  self.assertEqual({row['uuid'] for row in rows},{U})
 def test_midnight_and_start(self):
  self.put('2026-11-28-1.log.gz',['[23:59:59] [Server thread/INFO]: <시험> excluded']);self.put('2026-11-29-1.log.gz',['[00:00:00] [Server thread/INFO]: <시험> included']);scan(self.r,self.c);self.assertEqual(len(self.rows()),1)
 def test_rewrite_is_fail_closed(self):
  self.put('2026-11-29-1.log.gz',['[00:00:00] [Server thread/INFO]: <시험> a','[00:00:01] [Server thread/INFO]: <시험> b']);scan(self.r,self.c)
  self.put('2026-11-29-1.log.gz',['[00:00:00] [Server thread/INFO]: <시험> a','[00:00:01] [Server thread/INFO]: <시험> corruption'])
  with self.assertRaises(ValueError):scan(self.r,self.c)
  self.assertEqual(len(self.rows()),2)
 def test_backup_and_ambiguity(self):
  self.put('2026-11-29-1.log.gz',['[00:00:00] [Server thread/INFO]: <시험> a']);scan(self.r,self.c);backup(self.c,self.r/'backup.db')
  b=sqlite3.connect(self.r/'backup.db');self.assertEqual(b.execute('SELECT count(*) FROM events').fetchone()[0],1);b.close()
  self.assertEqual(parse('<시험> bad',{'시험':{U,'other'}},{})[1],'unresolved_identity')
 def test_public_kinds(self):
  names={'시험':{U}};profiles={U:'시험'}
  for message,kind in [('시험 left the game','leave'),('시험 has made the advancement [Stone Age]','advancement'),('시험 was slain by Zombie','death'),(f'run={U} target={U} event=nyan_delivery source=FIELD caller=field stage=start spawned=0','anomaly')]:self.assertEqual(parse(message,names,profiles)[0][0],kind)
 def test_unresolved_identity_retries_and_deleted_source_preserves_archive(self):
  self.put('2026-11-29-1.log.gz',['[00:00:00] [Server thread/INFO]: <새이름> hello']);scan(self.r,self.c);self.assertEqual(len(self.rows()),0)
  (self.r/'world/romangho-profile/profiles.json').write_text(json.dumps({'players':{U:'새이름'}}));scan(self.r,self.c);self.assertEqual(len(self.rows()),1);self.assertEqual(self.c.execute('SELECT count(*) FROM omissions').fetchone()[0],0)
  (self.r/'logs/2026-11-29-1.log.gz').unlink();scan(self.r,self.c);self.assertEqual(len(self.rows()),1)
if __name__=='__main__':unittest.main()
