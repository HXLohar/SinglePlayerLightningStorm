from dataclasses import asdict
import hashlib
from pathlib import Path
import tempfile
import unittest

from lightning_storm.app import GameAPI
from lightning_storm.core import Bets, ResolvedRound, Session, WheelResult, read_session
from lightning_storm.statistics import summarize
from lightning_storm.statistics import alternate_timelines, decimal_points
from fractions import Fraction
from test_app import FixedModel


class StatisticsTests(unittest.TestCase):
    def test_round_return_bucket_boundaries_and_skipped_peak_exclusion(self):
        amounts=[0,500,510,990,1000,2990,3000,9990,10000,29990,30000,99990,100000]
        records=[];balance=1000000
        for i,payout in enumerate(amounts,1):
            balance+=payout-1000
            records.append({'sequence':i,'skipped':False,'total_bet':1000,'payout':payout,
                            'effective_stake':10 if payout else 0,'balance_after':balance,
                            'payload':{'result':{'wheel':{'bonus':'Fireball','number':1,'boost':2},
                                                 'multiplier':payout//10 if payout else None,'details':{}}}})
        records.append({'sequence':14,'skipped':True,'total_bet':0,'payout':0,'effective_stake':0,
                        'balance_after':balance,'payload':{'result':{'wheel':{'bonus':'BatteryCharger','number':2,'boost':50},
                                                                     'multiplier':10000,'details':{}}}})
        result=summarize({'session':{'starting_balance':1000000,'balance':balance},'rounds':records})
        self.assertEqual([b['count'] for b in result['return_distribution']],[1,1,2,2,2,2,2,1])
        self.assertAlmostEqual(sum(b['percent'] for b in result['return_distribution']),100)
        self.assertEqual(result['outcomes']['Fireball'],{'hits':13,'boosted_hits':13,'max_multiplier':10000,'max_payout':'100000','percent':100*13/14})
        self.assertEqual(result['outcomes']['BatteryCharger'],{'hits':1,'boosted_hits':1,'max_multiplier':0,'max_payout':'0','percent':100/14})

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
        self.assertAlmostEqual(result['outcomes']['Leaf']['percent'],200/3)
        self.assertAlmostEqual(sum(row['percent'] for row in result['outcomes'].values()),100)
        self.assertEqual(result['max_drawdown'],'610')
        self.assertEqual([p['balance'] for p in result['balance_series']],['10000','9390','9390','9970'])
        self.assertEqual([p['total_bet'] for p in result['balance_series']],['0','610','0','20'])

    def test_archive_pages_filters_and_read_only_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            model=FixedModel()
            api=GameAPI(directory,model=model)
            api.new_game()
            bets=asdict(Bets.from_numbers({1:1}))
            for i in range(61):
                api.start_round(str(i),bets,i in (3,5))
                api.reveal_wheel(str(i))
                api.complete_round(str(i))
            path=api._session.path
            api.new_game()
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            history=api.get_history(path.name)
            self.assertEqual(len(history['records']),20)
            self.assertEqual(history['pages'],4)
            self.assertEqual(api.get_history(path.name,3)['records'][-1]['sequence'],1)
            skipped=api.get_history(path.name,0,'skipped','Leaf')
            self.assertEqual(skipped['filtered_rounds'],2)
            self.assertEqual(api.get_round(path.name,4)['record']['skipped'],True)
            self.assertFalse(api.get_round(path.name,999)['ok'])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),digest)
            self.assertEqual(api.get_state()['state']['balance'],'12750')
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
        self.assertTrue(all(row['percent']==0 for row in result['outcomes'].values()))
        self.assertEqual(result['net'],'0')
        self.assertEqual(len(result['balance_series']),1)

    def test_alternates_keep_fractional_mean_until_display_rounding(self):
        with tempfile.TemporaryDirectory() as directory, Session(directory) as session:
            for i in range(2):
                session.record_round(str(i),Bets.from_numbers({1:1}),ResolvedRound(WheelResult(1,'StormBonus'),1,{'options':[1,2,2]}))
            result=alternate_timelines(read_session(session.path))
        self.assertEqual([p['balance'] for p in result['series']['mean']],['10000.00','10013.33','10026.67'])
        self.assertEqual(result['series']['best'][-1]['balance'],'10040.00')
        self.assertEqual(result['series']['worst'][-1]['balance'],'10000.00')
        self.assertEqual((result['y_min'],result['y_max']),('0.00','12000.00'))
        self.assertEqual(decimal_points(Fraction(-1,8)),'-0.13')
        self.assertEqual(decimal_points(Fraction(10**30)+Fraction(1,3)),str(10**30)+'.33')

    def test_alternates_use_effective_chasers_skip_and_keep_other_bonuses(self):
        with tempfile.TemporaryDirectory() as directory, Session(directory) as session:
            bets=Bets.from_numbers({1:2},storm_chaser=2,x_chaser=1)
            result=ResolvedRound(WheelResult(1,'StormBonus',2),9,{'options':[3,6,9]})
            session.record_round('storm',bets,result)
            session.record_round('skip',bets,result,skipped=True)
            session.record_round('fire',Bets.from_numbers({1:1}),ResolvedRound(WheelResult(1,'Fireball'),5))
            report=alternate_timelines(read_session(session.path))
        self.assertEqual([p['balance'] for p in report['series']['mean']],['10000.00','10296.00','10296.00','10376.00'])
        self.assertEqual(report['series']['best'][-1]['balance'],'10676.00')
        self.assertEqual(report['series']['worst'][-1]['balance'],'10076.00')

    def test_negative_hypothetical_continues_and_axis_uses_highest_line(self):
        with tempfile.TemporaryDirectory() as directory, Session(directory) as session:
            for i in range(20):
                session.record_round(str(i),Bets.full(),ResolvedRound(WheelResult(1,'HotSpot'),1000,{'options':[1,1000]}))
            report=alternate_timelines(read_session(session.path))
        self.assertEqual(report['series']['worst'][-1]['balance'],'-1800.00')
        self.assertEqual(report['y_max'],'417690.00')

    def test_legacy_missing_options_retain_real_payout_and_flag_gap(self):
        with tempfile.TemporaryDirectory() as directory, Session(directory) as session:
            session.record_round('old',Bets.from_numbers({1:1}),ResolvedRound(WheelResult(1,'HotSpot'),100))
            report=alternate_timelines(read_session(session.path))
        self.assertEqual(report['missing_option_rounds'],[1])
        self.assertEqual(report['series']['mean'][-1]['balance'],'11980.00')

    def test_axis_contains_hypothetical_peak_above_actual_peak(self):
        with tempfile.TemporaryDirectory() as directory, Session(directory) as session:
            session.record_round('low',Bets.from_numbers({1:1}),ResolvedRound(WheelResult(1,'HotSpot'),1,{'options':[1,1000]}))
            report=alternate_timelines(read_session(session.path))
        self.assertEqual(report['y_max'],'31479.00')


if __name__=='__main__':
    unittest.main()
