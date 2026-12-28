from pathlib import Path
import sqlite3
import unittest
from history import record

class TestHistory(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(Path(__file__).with_name('schema.sql').read_text())

    def test_retention(self):
        for i in range(1, 55):
            record(self.db, i, 'sample')
        self.assertEqual(self.db.execute('SELECT min(revision),max(revision),count(*) FROM history').fetchone(), (5,54,50))

    def test_duplicate(self):
        record(self.db, 1, 'sample')
        with self.assertRaises(sqlite3.IntegrityError):
            record(self.db, 1, 'duplicate')

    def test_rollback(self):
        record(self.db, 1, 'sample')
        self.db.rollback()
        self.assertEqual(self.db.execute('SELECT count(*) FROM history').fetchone()[0], 0)
