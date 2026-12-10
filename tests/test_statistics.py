from dataclasses import asdict
import hashlib
from pathlib import Path
import tempfile
import unittest

from lightning_storm.app import GameAPI
from lightning_storm.core import Bets, ResolvedRound, Session, WheelResult, read_session
from lightning_storm.statistics import summarize
from test_app import FixedModel


class StatisticsTests(unittest.TestCase):
    def test_paid_skip_denominator_and_curve_reconcile(self):
        with tempfile.TemporaryDirectory() as directory:
            with Session(directory) as session:
                session.record_round('loss',Bets.full(),ResolvedRound(WheelResult()))
                session.record_round('skip',Bets.full(),ResolvedRound(WheelResult()),skipped=True)
                session.record_round('win',Bets.from_numbers({1:1}),ResolvedRound(WheelResult(1,'Fireball'),30))
                path=session.path
            result=summarize(read_session(path))
        self.assertEqual((result['rounds'],result['paid_rounds'],result['skipped_rounds']),(3,2,1))
        self.assertEqual(result['total_bet'],'630')
        self.assertEqual(result['total_payout'],'600')
        self.assertAlmostEqual(result['gross_return'],600/630)
        self.assertEqual(result['net'],'-30')
        self.assertEqual(result['max_drawdown'],'610')
        self.assertEqual([p['balance'] for p in result['balance_series']],['10000','9390','9390','9970'])

    def test_archive_pages_filters_and_read_only_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            model=FixedModel()
            api=GameAPI(directory,model=model)
            api.new_game()
            bets=asdict(Bets.from_numbers({1:1}))
            for i in range(61):
                api.start_round(str(i),bets,i in (3,5))
            path=api._session.path
            api.new_game()
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            history=api.get_history(path.name)
            self.assertEqual(len(history['records']),50)
            self.assertEqual(history['pages'],2)
            self.assertEqual(api.get_history(path.name,1)['records'][-1]['sequence'],1)
            skipped=api.get_history(path.name,0,'skipped','Leaf')
            self.assertEqual(skipped['filtered_rounds'],2)
            self.assertEqual(api.get_round(path.name,4)['record']['skipped'],True)
            self.assertFalse(api.get_round(path.name,999)['ok'])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),digest)
            self.assertEqual(api.get_state()['state']['balance'],'10000')
            self.assertEqual(len(api.list_saves()['saves']),2)
            for bad in ('../escape.sqlite',str(path),'missing.sqlite'):
                self.assertFalse(api.get_history(bad)['ok'])
            Path(directory,'broken.sqlite').write_bytes(b'invalid file')
            self.assertEqual(len([s for s in api.list_saves()['saves'] if s.get('error')]),1)
            self.assertFalse(api.get_history('broken.sqlite')['ok'])
            api._close()

    def test_empty_session_has_no_fake_return_percentage(self):
        with tempfile.TemporaryDirectory() as directory, Session(directory) as session:
            result=summarize(read_session(session.path))
        self.assertIsNone(result['gross_return'])
        self.assertEqual(result['net'],'0')
        self.assertEqual(len(result['balance_series']),1)


if __name__=='__main__':
    unittest.main()
