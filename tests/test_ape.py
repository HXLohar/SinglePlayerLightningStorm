from contextlib import closing
from dataclasses import asdict
import tempfile
import unittest
from unittest.mock import patch

from lightning_storm.app import GameAPI
from lightning_storm.achievements import Achievements, eligible
from lightning_storm.bonuses import hot_spot, lightning_storm
from lightning_storm.core import Bets, ResolvedRound, Session, WheelResult, read_session
from lightning_storm.statistics import summarize
from test_app import FixedModel


class ApeTests(unittest.TestCase):
    def setUp(self):
        self.elapsed=0.0
        self.waits=[]
        def wait(seconds):
            self.waits.append(seconds)
            self.elapsed+=seconds
        clock_patch=patch('lightning_storm.app.monotonic',side_effect=lambda:self.elapsed)
        sleep_patch=patch('lightning_storm.app.sleep',side_effect=wait)
        clock_patch.start();self.addCleanup(clock_patch.stop)
        sleep_patch.start();self.addCleanup(sleep_patch.stop)
        self.temp=tempfile.TemporaryDirectory()
        self.model=FixedModel()
        self.api=GameAPI(self.temp.name,model=self.model,seed=42)
        self.api.new_game()
        self.bet=asdict(Bets.from_numbers({1:1},base_bet=10))

    def tearDown(self):
        self.api._close()
        self.temp.cleanup()

    def activate(self):
        self.assertTrue(self.api.enable_degenerate()['ok'])
        response=self.api.enable_ape()
        self.assertTrue(response['ok'],response)
        return response['state']

    def test_activation_requires_degenerate_and_idle_and_resets(self):
        self.assertFalse(self.api.enable_ape()['ok'])
        self.api.enable_degenerate()
        self.api.start_round('pending',self.bet)
        self.assertFalse(self.api.enable_ape()['ok'])
        self.api.reveal_wheel('pending');self.api.complete_round('pending')
        active=self.api.enable_ape()['state']
        self.assertTrue(active['ape_mode'] and active['degenerate_mode'])
        self.assertIsNone(active['balance_floor'])
        self.assertFalse(self.api.enable_degenerate()['ok'])
        saved=read_session(self.api._session.path)['session']
        self.assertTrue(saved['ape_mode'] and saved['ape_activated_at'])
        self.assertIsNone(saved['balance_floor'])
        fresh=self.api.new_game()['state']
        self.assertFalse(fresh['ape_mode'] or fresh['degenerate_mode'])
        self.assertEqual(fresh['balance_floor'],'0')

    def test_degenerate_keeps_the_debt_wager_cap_but_ape_removes_it(self):
        for ape in (False,True):
            with self.subTest(ape=ape),Session(self.temp.name) as session:
                session.enable_degenerate()
                if ape:session.enable_ape()
                session.validate_bet(10000)
                if ape:session.validate_bet(10001)
                else:
                    with self.assertRaisesRegex(ValueError,'5000'):session.validate_bet(10001)
                session.record_round('zero',Bets.from_numbers({1:1000},base_bet=10),ResolvedRound(WheelResult()))
                if ape:
                    session.record_round('large-debt',Bets.from_numbers({1:10000},base_bet=10),ResolvedRound(WheelResult()))
                    self.assertEqual(session.balance,-100000)
                    win=session.record_round('large-win',Bets.from_numbers({1:501},base_bet=10),ResolvedRound(WheelResult(1,'Fireball'),10000))
                    self.assertEqual(win['payout'],50100000)
                else:
                    with self.assertRaisesRegex(ValueError,'5000'):
                        session.record_round('large-win',Bets.from_numbers({1:501},base_bet=10),ResolvedRound(WheelResult(1,'Fireball'),10000))
                    self.assertEqual(session.balance,0)
                    for i in range(6):session.record_round(f'debt-{i}',Bets.from_numbers({1:500},base_bet=10),ResolvedRound(WheelResult()))
                    self.assertEqual(session.balance,-30000)
                    with self.assertRaisesRegex(ValueError,'balance'):session.validate_bet(10)

    def test_extreme_batch_keeps_all_rounds_and_is_idempotent(self):
        self.activate()
        wager=asdict(Bets.from_numbers({1:1000},base_bet=10))
        response=self.api.extreme_auto_spin('batch',wager,100)
        self.assertTrue(response['ok'],response)
        summary=response['summary']
        self.assertEqual((summary['completed'],summary['total_bet'],summary['payout'],summary['net']),(100,1000000,0,-1000000))
        self.assertEqual((summary['balance_before'],summary['balance_after']),(10000,-990000))
        self.assertEqual((summary['first_sequence'],summary['last_sequence']),(1,100))
        self.assertEqual(sum(summary['outcomes'].values()),100)
        self.assertEqual(summary['outcomes']['Leaf'],100)
        self.assertIsNone(summary['stopped_reason'])
        self.assertFalse(response['state']['pending'])
        archive=read_session(self.api._session.path)
        self.assertTrue(all(r['payload']['result']['details']['ape_mode'] for r in archive['rounds']))
        stats=summarize(archive)
        self.assertEqual((stats['rounds'],len(stats['balance_series'])),(100,101))
        self.assertEqual(stats['ending_balance'],'-990000')
        self.assertEqual(self.api.extreme_auto_spin('batch',wager,100),response)
        self.assertEqual(self.model.draws,100)
        self.assertFalse(self.api.extreme_auto_spin('batch',self.bet,100)['ok'])
        self.assertFalse(self.api.extreme_auto_spin('batch',wager,250)['ok'])

    def test_every_batch_size_and_invalid_requests(self):
        self.assertFalse(self.api.extreme_auto_spin('locked',self.bet,100)['ok'])
        self.activate()
        for rounds in (100,250,500,1000,2000):
            started=self.elapsed
            response=self.api.extreme_auto_spin(str(rounds),self.bet,rounds)
            self.assertTrue(response['ok'],response)
            self.assertEqual(response['summary']['completed'],rounds)
            self.assertAlmostEqual(self.elapsed-started,rounds/50)
        self.assertEqual(self.api.get_state()['state']['completed_rounds'],3850)
        before=self.model.draws
        for rounds in (10,99,101,2001,99999,100001,999999,1000001,True,'100'):
            self.assertFalse(self.api.extreme_auto_spin('invalid',self.bet,rounds)['ok'])
        self.assertFalse(self.api.extreme_auto_spin('',self.bet,100)['ok'])
        self.assertFalse(self.api.extreme_auto_spin('empty',asdict(Bets()),100)['ok'])
        self.assertFalse(self.api.extreme_auto_spin('too-big',asdict(Bets.from_numbers({1:1001},base_bet=10)),100)['ok'])
        self.assertEqual(self.model.draws,before)

    def test_extreme_cost_cap_is_10000_even_with_available_positive_funds(self):
        self.activate();self.api.new_game();self.activate()
        wager=asdict(Bets.from_numbers({1:1001},base_bet=10))
        response=self.api.extreme_auto_spin('too-large',wager,100)
        self.assertFalse(response['ok'])
        self.assertIn('10000',response['error'])
        self.assertEqual(self.api.get_state()['state']['balance'],'10250')
        self.assertEqual(self.model.draws,0)
        chaser=asdict(Bets(base_bet=10,x_chaser=129))
        self.assertFalse(self.api.extreme_auto_spin('chaser-too-large',chaser,100)['ok'])
        self.assertEqual(self.model.draws,0)
        self.assertIsNone(self.api.get_extreme_progress('too-large')['progress'])
        for i in range(3):
            request=f'normal-large-{i}'
            self.assertTrue(self.api.start_round(request,wager)['ok'])
            self.api.reveal_wheel(request);self.api.complete_round(request)
        self.assertEqual(self.api.get_state()['state']['balance'],'-19780')

    def test_chip_unlock_and_limits_are_enforced_before_drawing(self):
        self.assertEqual(self.api.get_state()['state']['base_bets'],[10,50,250,1000])
        active=self.activate()
        self.assertEqual(active['base_bets'],[10,50,250,1000,10000])
        self.assertEqual(active['bet_limits'],[100000]*20+[50000,30000])
        for index in range(22):
            counts=[0]*22;counts[index]=active['bet_limits'][index]//10+1
            bets=asdict(Bets(10,counts[:20],counts[20],counts[21]))
            reply=self.api.start_round(f'over-{index}',bets)
            self.assertFalse(reply['ok'])
            self.assertIn('Spot bet limit',reply['error'])
        self.assertEqual(self.model.draws,0)
        self.assertEqual(self.api.get_state()['state']['balance'],'10000')
        self.assertNotIn(10000,self.api.new_game()['state']['base_bets'])

    def test_choice_bonuses_are_random_and_saved_with_full_boards(self):
        self.activate()
        for index,bonus in enumerate((hot_spot([3]*108,[r*9+c for r in range(3) for c in range(3)]),
                lightning_storm([400,30,50,200,15,20,100,10],[2,3,5],[([0],2),([7],None),([1],0)]))):
            self.model.bonus=bonus
            result=self.api.extreme_auto_spin(f'choices-{index}',self.bet,100)
            self.assertTrue(result['ok'],result)
            records=read_session(self.api._session.path)['rounds'][-100:]
            choices=set()
            for record in records:
                details=record['payload']['result']['details']
                choices.add(details['choice'])
                self.assertEqual(details['choice_method'],'random')
                self.assertEqual(record['payout'],10*bonus.options[details['choice']])
                self.assertEqual(len(details['options']),len(bonus.options))
                self.assertTrue(details['metadata'])
            self.assertGreater(len(choices),1)

    def test_ape_disables_all_achievements_including_recovery_and_skips(self):
        self.activate()
        self.model.bonus=None
        self.api.extreme_auto_spin('losses',self.bet,100)
        self.model.bonus=hot_spot([5000]*108,[r*9+c for r in range(3) for c in range(3)],boost=50)
        self.api.extreme_auto_spin('wins',self.bet,100)
        self.api.start_round('skip-win',self.bet,True)
        self.api.reveal_wheel('skip-win');self.api.complete_round('skip-win')
        store=Achievements(self.temp.name)
        self.assertEqual({r['id'] for r in store.public() if r['unlocked_at']},{'degenerate'})
        store.reconcile()
        self.assertEqual({r['id'] for r in store.public() if r['unlocked_at']},{'degenerate'})
        record=read_session(self.api._session.path)['rounds'][-1]
        for rule in store.catalog:
            self.assertFalse(eligible(rule['rule'],rule['target'],[record]*10,True),rule['id'])
        self.assertEqual(next(r for r in store.public() if r['id']=='leaf_10')['stars'],5)

    def test_uniform_pacing_counts_work_and_does_not_delay_slow_batches(self):
        original=self.model.draw
        for work,expected in ((.007,2.0),(.03,3.0)):
            with self.subTest(work=work):
                self.api.new_game();self.activate();self.elapsed=0;self.waits.clear()
                def draw():
                    self.elapsed+=work
                    return original()
                self.model.draw=draw
                result=self.api.extreme_auto_spin(str(work),self.bet,100)
                self.assertTrue(result['ok'],result)
                self.assertAlmostEqual(self.elapsed,expected)
                if work<.02:
                    self.assertEqual(len(self.waits),100)
                    self.assertTrue(all(abs(value-.013)<.000001 for value in self.waits))
                else:self.assertEqual(self.waits,[])
                self.assertEqual(self.api.get_extreme_progress(str(work))['progress']['completed'],100)

    def test_drunk_batches_save_partial_results_without_any_pacing(self):
        original=self.model.draw
        for rounds in (100000,1000000):
            with self.subTest(rounds=rounds):
                self.api.new_game();self.activate();self.elapsed=0;self.waits.clear()
                balance=self.api._session.balance
                first=self.model.draws
                def draw():
                    if self.model.draws-first==17:raise ValueError('Stop fixture')
                    return original()
                self.model.draw=draw
                response=self.api.extreme_auto_spin(str(rounds),self.bet,rounds)
                self.assertTrue(response['ok'],response)
                summary=response['summary']
                self.assertEqual((summary['requested'],summary['completed'],summary['total_bet'],summary['net']),(rounds,17,170,-170))
                self.assertEqual(summary['stopped_reason'],'Stop fixture')
                self.assertEqual(self.waits,[])
                self.assertEqual(self.elapsed,0)
                self.assertEqual(len(self.api._requests),0)
                self.assertEqual(self.api.get_extreme_progress(str(rounds))['progress']['completed'],17)
                archive=read_session(self.api._session.path)
                self.assertEqual(len(archive['rounds']),17)
                self.assertEqual(archive['rounds'][-1]['balance_after'],balance-170)
                self.assertEqual(self.api.extreme_auto_spin(str(rounds),self.bet,rounds),response)
                self.assertEqual(self.model.draws-first,17)

    def test_drunk_batch_loop_completes_both_counts_with_bounded_cache(self):
        self.activate()
        self.api.start_round('ordinary',self.bet);self.api.reveal_wheel('ordinary');self.api.complete_round('ordinary')
        template=self.api._last
        def start(request_id,payload):
            self.api._requests[request_id]={'signature':'fixture'}
            self.assertLessEqual(len(self.api._requests),2)
            self.api._pending={'id':request_id,'fallback_choice':None,'bonus':None}
        def finish(choice):
            self.api._last={**template,'sequence':self.api._last['sequence']+1}
            self.api._pending=None
        with patch.object(self.api,'_start_round',new=start),patch.object(self.api,'_finish',new=finish):
            for rounds in (100000,1000000):
                first=self.api._last['sequence']+1
                response=self.api.extreme_auto_spin(f'loop-{rounds}',self.bet,rounds)
                self.assertTrue(response['ok'],response)
                summary=response['summary']
                self.assertEqual((summary['completed'],summary['first_sequence'],summary['last_sequence']),(rounds,first,first+rounds-1))
                self.assertEqual((summary['total_bet'],summary['net']),(rounds*10,-rounds*10))
                self.assertIsNone(summary['stopped_reason'])
                self.assertEqual(summary['outcomes']['Leaf'],rounds)
                self.assertEqual(self.api.get_extreme_progress(f'loop-{rounds}')['progress']['completed'],rounds)
                self.assertEqual(set(self.api._requests),{'ordinary'})
        self.assertEqual(self.waits,[])

    def test_progress_is_live_while_the_batch_owns_the_game_lock(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        self.activate()
        original=self.model.draw;blocked=Event();release=Event()
        def draw():
            if self.model.draws==3:
                blocked.set()
                if not release.wait(5):raise ValueError('Test timed out')
            return original()
        self.model.draw=draw
        self.assertIsNone(self.api.get_extreme_progress('progress')['progress'])
        with ThreadPoolExecutor(max_workers=1) as pool:
            job=pool.submit(self.api.extreme_auto_spin,'progress',self.bet,100)
            try:
                self.assertTrue(blocked.wait(5))
                progress=self.api.get_extreme_progress('progress')
                self.assertEqual(progress['progress'],{'id':'progress','completed':3,'requested':100})
                progress['progress']['completed']=99
                self.assertEqual(self.api.get_extreme_progress('progress')['progress']['completed'],3)
                self.assertIsNone(self.api.get_extreme_progress('another')['progress'])
            finally:release.set()
            self.assertTrue(job.result()['ok'])
        self.assertEqual(self.api.get_extreme_progress('progress')['progress']['completed'],100)
        self.assertFalse(self.api.get_extreme_progress(None)['ok'])
        self.api.new_game()
        self.assertIsNone(self.api.get_extreme_progress('progress')['progress'])

    def test_drunk_stop_does_not_wait_for_the_game_lock_and_keeps_current_round(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        self.activate()
        self.assertFalse(self.api.stop_extreme(None)['ok'])
        self.assertFalse(self.api.stop_extreme('inactive')['accepted'])
        original=self.model.draw;blocked=Event();release=Event()
        def draw():
            if self.model.draws==3:
                blocked.set()
                if not release.wait(5):raise ValueError('Test timed out')
            return original()
        self.model.draw=draw
        with ThreadPoolExecutor(max_workers=1) as pool:
            job=pool.submit(self.api.extreme_auto_spin,'drunk-stop',self.bet,1000000)
            try:
                self.assertTrue(blocked.wait(5))
                self.assertFalse(self.api.stop_extreme('wrong-id')['accepted'])
                self.assertTrue(self.api.stop_extreme('drunk-stop')['accepted'])
                self.assertTrue(self.api.stop_extreme('drunk-stop')['accepted'])
                self.assertFalse(job.done())
            finally:release.set()
            response=job.result(timeout=5)
        self.assertTrue(response['ok'],response)
        summary=response['summary']
        self.assertEqual((summary['completed'],summary['total_bet'],summary['payout'],summary['net']),(4,40,0,-40))
        self.assertTrue(summary['cancelled'])
        self.assertIsNone(summary['stopped_reason'])
        self.assertEqual(summary['last_sequence'],4)
        self.assertIsNone(response['state']['pending'])
        self.assertEqual(self.api.get_extreme_progress('drunk-stop')['progress']['completed'],4)
        self.assertFalse(self.api.stop_extreme('drunk-stop')['accepted'])
        self.assertEqual(len(read_session(self.api._session.path)['rounds']),4)
        self.assertEqual(self.api.extreme_auto_spin('drunk-stop',self.bet,1000000),response)
        self.assertEqual(self.model.draws,4)
        self.assertEqual(self.waits,[])
        self.model.draw=original
        following=self.api.extreme_auto_spin('next-batch',self.bet,100)
        self.assertTrue(following['ok'],following)
        self.assertEqual(following['summary']['completed'],100)
        self.assertFalse(following['summary']['cancelled'])

    def test_paced_batches_cannot_be_cancelled_with_drunk_stop(self):
        self.activate()
        original=self.model.draw
        accepted=[]
        def draw():
            accepted.append(self.api.stop_extreme('paced')['accepted'])
            return original()
        self.model.draw=draw
        result=self.api.extreme_auto_spin('paced',self.bet,100)
        self.assertTrue(result['ok'],result)
        self.assertEqual(accepted,[False]*100)
        self.assertFalse(result['summary']['cancelled'])

    def test_top_five_rank_final_multiplier_then_boost_then_latest_round(self):
        from lightning_storm.bonuses import BonusResult
        self.activate()
        draws=[]
        for name in ('BatteryCharger','MonsterMash','Fireball','HotSpot','StormBonus'):
            for boost,options in [(2,(15,)),(50,(9,)),(5,(22,)),(10,(22,)),(1,(30,)),(10,(22,)),(1,(30,))]:
                if name in ('HotSpot','StormBonus'):options=(options[0],options[0]+10,options[0]+20)
                draws.append(BonusResult(name,boost,options,(),{}))
        original=self.model.draw
        def draw():
            self.model.bonus=draws[self.model.draws] if self.model.draws<len(draws) else None
            return original()
        self.model.draw=draw
        response=self.api.extreme_auto_spin('top',self.bet,100)
        self.assertTrue(response['ok'],response)
        records=read_session(self.api._session.path)['rounds']
        for name,top in response['summary']['top_results'].items():
            candidates=[r for r in records if r['payload']['result']['wheel']['bonus']==name]
            expected=sorted(candidates,key=lambda r:(-r['payload']['result']['multiplier'],-r['payload']['result']['wheel']['boost'],-r['sequence']))[:5]
            self.assertEqual([r['sequence'] for r in top],[r['sequence'] for r in expected])
            for result,record in zip(top,expected):
                original=record['payload']['result']
                self.assertEqual((result['boost'],result['number'],result['multiplier']),(original['wheel']['boost'],original['wheel']['number'],original['multiplier']))
                self.assertEqual(result['mean'],original['details']['final_summary']['mean'] if name in ('HotSpot','StormBonus') else None)
                self.assertEqual(result['participated'],record['effective_stake']>0)
        # Final multiplier wins first; tied boosts prefer the later occurrence.
        self.assertEqual([r['boost'] for r in response['summary']['top_results']['Fireball']],[1,1,10,10,5])
        self.assertEqual([r['sequence'] for r in response['summary']['top_results']['Fireball']],[21,19,20,18,17])
        self.assertEqual(self.api.extreme_auto_spin('top',self.bet,100)['summary'],response['summary'])

    def test_top_five_participation_uses_chaser_effective_stakes_and_batch_round_range(self):
        from lightning_storm.bonuses import BonusResult
        self.activate()
        wager=asdict(Bets(base_bet=10,x_chaser=1))
        for index,boost in enumerate((1,2)):
            self.model.bonus=BonusResult('MonsterMash',boost,(100,),(),{})
            result=self.api.extreme_auto_spin(f'coverage-{boost}',wager,100)
            self.assertTrue(result['ok'],result)
            summary=result['summary']
            self.assertEqual((summary['first_sequence'],summary['last_sequence']),(index*100+1,(index+1)*100))
            self.assertEqual(summary['outcomes']['MonsterMash'],100)
            self.assertTrue(all(row['participated']==(boost>1) for row in summary['top_results']['MonsterMash']))
            records=read_session(self.api._session.path)['rounds'][-100:]
            self.assertTrue(all(row['effective_stake']==(10 if boost>1 else 0) for row in records))
            self.assertTrue(all(row['participated']==(boost>1) for row in result['state']['recent_rounds']))

    def test_partial_and_leaf_only_batches_do_not_invent_top_results(self):
        self.activate()
        original=self.model.draw
        def draw():
            if self.model.draws==1:raise ValueError('Stopped test batch')
            return original()
        self.model.draw=draw
        result=self.api.extreme_auto_spin('leaf-top',self.bet,100)
        self.assertEqual(result['summary']['completed'],1)
        self.assertEqual(self.api.get_extreme_progress('leaf-top')['progress']['completed'],1)
        self.assertEqual(len(result['summary']['top_results']),5)
        self.assertTrue(all(not values for values in result['summary']['top_results'].values()))

    def test_legacy_archives_without_ape_column_stay_read_only_and_finite(self):
        import hashlib
        import sqlite3
        with Session(self.temp.name) as session:
            session.enable_degenerate();path=session.path
        with closing(sqlite3.connect(path)) as db:
            with db:db.execute('ALTER TABLE session DROP COLUMN ape_activated_at')
        before=hashlib.sha256(path.read_bytes()).hexdigest()
        saved=read_session(path)['session']
        self.assertFalse(saved['ape_mode'])
        self.assertIsNone(saved['ape_activated_at'])
        self.assertEqual(saved['balance_floor'],-30000)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),before)

    def test_normal_ape_rounds_and_skips_cannot_unlock_achievements(self):
        self.activate()
        self.model.bonus=hot_spot([5000]*108,[r*9+c for r in range(3) for c in range(3)],boost=50)
        for skipped in (False,True):
            request=f'normal-{skipped}'
            self.assertTrue(self.api.start_round(request,self.bet,skipped)['ok'])
            response=self.api.reveal_wheel(request)
            if response['state']['pending']['phase']=='choice':self.api.choose(request,0,'random')
            result=self.api.complete_round(request)
            self.assertTrue(result['ok'],result)
            self.assertTrue(result['state']['last_round']['payload']['result']['details']['ape_mode'])
        self.assertEqual({r['id'] for r in self.api.get_achievements()['achievements'] if r['unlocked_at']},{'degenerate'})

    def test_cold_recovery_uses_mode_timestamp_for_core_only_rounds(self):
        with Session(self.temp.name) as session:
            session.enable_degenerate();session.enable_ape()
            session.record_round('raw',Bets.from_numbers({1:1},base_bet=10),ResolvedRound(WheelResult(1,'Fireball',50),10000))
        store=Achievements(self.temp.name);store.reconcile()
        self.assertEqual({r['id'] for r in store.public() if r['unlocked_at']},{'degenerate'})
