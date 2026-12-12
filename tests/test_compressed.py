import json
import sqlite3
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from lightning_storm.core import Session, Bets, ResolvedRound, WheelResult, read_round, read_session
from lightning_storm.compress import compress_save
from lightning_storm.history import History
from lightning_storm.statistics import summarize


class StorageTests(unittest.TestCase):
    def test_block_boundary_retry_and_detail(self):
        with tempfile.TemporaryDirectory() as directory, Session(directory) as game:
            bets = Bets.from_numbers({1:1},base_bet=10)
            result = ResolvedRound(WheelResult(1,'StormBonus',1),30,{'options':[30,31,100]})
            records = [game.record_round(str(i),bets,result) for i in range(103)]
            self.assertEqual(game.record_round('0',bets,result),records[0])
            self.assertEqual(read_session(game.path)['rounds'],records)
            with patch('lightning_storm.core.zlib.decompress',side_effect=AssertionError):
                history = History(game.path)
                self.assertEqual(history.page(1,'paid','StormBonus')['filtered_rounds'],103)
                self.assertEqual(read_round(game.path,101),records[100])
            self.assertEqual(read_round(game.path,100),records[99])
            self.assertEqual(history.summary,summarize(read_session(game.path)))

    def test_snapshot_threshold_and_lossless_conversion(self):
        with tempfile.TemporaryDirectory() as directory:
            with Session(directory) as game:
                path = game.path
                game.record_round('one',Bets.from_numbers({1:1},base_bet=10),ResolvedRound(WheelResult()))
            db = sqlite3.connect(path)
            try:
                db.executescript('DROP TABLE blocks; PRAGMA user_version=1;')
                db.execute("""WITH RECURSIVE n(i) AS (VALUES(2) UNION ALL SELECT i+1 FROM n WHERE i<50000)
                    INSERT INTO rounds SELECT i,i,settled_at,0,10,0,0,10010-i*10,10000-i*10,payload
                    FROM n CROSS JOIN rounds WHERE sequence=1""")
                db.execute("UPDATE session SET balance='-490000'")
                db.commit()
                self.assertEqual(len(History(path).summary['balance_series']),50001)
                db.execute("""INSERT INTO rounds SELECT 50001,'last',settled_at,1,0,0,0,-490000,-490000,payload
                              FROM rounds WHERE sequence=1""")
                db.commit()
            finally:
                db.close()
            before = path.read_bytes()
            copy = compress_save(path)
            self.assertEqual(before,path.read_bytes())
            with self.assertRaises(FileExistsError):
                compress_save(path)
            h = History(copy)
            self.assertEqual(h.summary,History(path).summary)
            points = h.summary['balance_series']
            self.assertEqual([r['sequence'] for r in points],list(range(0,50001,100))+[50001])
            self.assertEqual(points[-1]['cumulative_bet'],'500000')
            self.assertEqual(sum(len(json.loads(zlib.decompress(c))) for c in h.chunks),50001)
            self.assertEqual(read_round(copy,50000),read_round(path,50000))
