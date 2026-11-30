import datetime as dt
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from archive import backup, connect
from service import event_page

DAY = '2026-11-29'
EPOCH = 'a'*32

class Incremental(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/'archive.db'
        self.db = connect(self.path)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def add(self, ident, stamp='12:00:00'):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?)',
                            (ident, DAY, DAY+'T'+stamp+'+09:00','chat','uuid','name','same'))

    def page(self, cursor='', epoch=EPOCH):
        return event_page(self.db, DAY, cursor, epoch)

    def test_same_second_reverse_hash_and_late_and_duplicate(self):
        self.add('f'*64)
        cursor = self.page()['cursor']
        self.add('0'*64)
        self.add('0'*64)
        self.add('1'*64,'08:00:00')
        self.assertEqual([e['id'] for e in self.page(cursor)['events']],['0'*64,'1'*64])

    def test_paging_concurrent_writer_and_disconnect(self):
        keys=[hashlib.sha256(str(i).encode()).hexdigest() for i in range(642)]
        for key in keys[:411]: self.add(key)
        first=self.page()
        with sqlite3.connect(self.path) as writer:
            writer.execute('BEGIN')
            for key in keys[411:]:
                writer.execute('INSERT INTO events SELECT ?,day,at,kind,uuid,name,text FROM events LIMIT 1',(key,))
            self.assertEqual(len(self.page(first['cursor'])['events']),200)
        writer.close()
        seen=list(first['events'])
        # The response read during the open transaction was lost. Resume from the acknowledged page.
        cursor=first['cursor']
        while True:
            page=self.page(cursor)
            seen.extend(page['events'])
            cursor=page['cursor']
            if not page['more']:break
        self.assertEqual([e['id'] for e in seen],keys)
        self.assertFalse(self.page(cursor)['events'])

    def test_backup_restore_with_reused_position(self):
        self.add('a'*64)
        saved=self.path.with_suffix('.bak')
        backup(self.db,saved)
        self.add('b'*64)
        cursor=self.page()['cursor']
        self.db.close()
        self.db=connect(saved)
        self.add('c'*64)
        result=self.page(cursor,'b'*32)
        self.assertTrue(result['reset'])
        self.assertEqual([e['id'] for e in result['events']],['a'*64,'c'*64])

    def test_legacy_db_and_cursor(self):
        self.db.close()
        path=self.path.with_suffix('.old')
        c=sqlite3.connect(path)
        c.execute('CREATE TABLE events(id TEXT PRIMARY KEY,day TEXT,at TEXT,kind TEXT,uuid TEXT,name TEXT,text TEXT)')
        row=('a'*64,DAY,DAY+'T01:02:03+09:00','chat','uuid','닉네임','기존 메시지')
        c.execute('INSERT INTO events VALUES (?,?,?,?,?,?,?)',row)
        c.commit()
        c.close()
        for _ in range(2):
            self.db=connect(path)
            self.assertEqual(tuple(self.db.execute('SELECT * FROM events').fetchone()),row)
            self.assertEqual(self.db.execute('SELECT count(*) FROM arrival').fetchone()[0],1)
            result=self.page(row[2]+'|'+row[0])
            self.assertTrue(result['reset'])
            self.assertEqual(result['events'][0]['name'],row[5])
            self.db.close()
        self.db=connect(path)

