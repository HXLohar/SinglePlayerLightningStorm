from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import tempfile
import unittest
from unittest.mock import patch

from lightning_storm.app import GameAPI, transport, WINDOW_TITLES
from lightning_storm.bonuses import BonusResult, hot_spot, lightning_storm, fireball
from lightning_storm.achievements import Achievements
from lightning_storm.core import ResolvedRound, Bets, WheelResult, Session, read_session


class FixedModel:
    version = 'ui-test-model'
    def __init__(self, bonus=None):
        self.bonus = bonus
        self.draws = 0
    def configuration(self):
        return {'version':self.version}
    def draw(self):
        self.draws += 1
        symbols = ['BatteryCharger']*6+['MonsterMash']*5+['Fireball']*4+['HotSpot']*4+['StormBonus']
        if self.bonus:
            index=symbols.index(self.bonus.bonus)
            symbols[0],symbols[index]=symbols[index],symbols[0]
        return (WheelResult(1, self.bonus.bonus,self.bonus.boost) if self.bonus else WheelResult(), self.bonus,
                [(name,self.bonus.boost if i==0 and self.bonus else 2 if i==1 else 1) for i,name in enumerate(symbols)])


class AppTests(unittest.TestCase):
    def test_first_launch_defaults_to_english_and_invalid_preference_falls_back(self):
        self.assertEqual(self.api.get_state()['state']['language'],'en')
        self.api._preferences.write_text('{"language":"unsupported"}',encoding='utf-8')
        reopened=GameAPI(self.temp.name,model=FixedModel())
        try:
            self.assertEqual(reopened.get_state()['state']['language'],'en')
        finally:
            reopened._close()

    def test_rainbow_chip_uses_available_balance_with_inclusive_threshold(self):
        self.assertNotIn(10000,self.api.get_state()['state']['base_bets'])
        self.model.bonus=BonusResult('Fireball',1,(9001,),(),{})
        self.api.start_round('reach-threshold',asdict(Bets.from_numbers({1:1},base_bet=10)))
        high=self.settle('reach-threshold')['state']
        self.assertEqual(high['balance'],'100000')
        self.assertIn(10000,high['base_bets'])
        self.model.bonus=BonusResult('Fireball',1,(2,),(),{})
        pending=self.api.start_round('reserved',asdict(Bets.from_numbers({1:1},base_bet=10)))['state']
        self.assertEqual(pending['balance'],'99990')
        self.assertNotIn(10000,pending['base_bets'])
        settled=self.settle('reserved')['state']
        self.assertEqual(settled['balance'],'100010')
        self.assertIn(10000,settled['base_bets'])
        self.model.bonus=None
        self.api.start_round('below-threshold',asdict(Bets.from_numbers({1:2},base_bet=10)))
        low=self.settle('below-threshold')['state']
        self.assertEqual(low['balance'],'99990')
        self.assertNotIn(10000,low['base_bets'])

    def test_pending_bet_deduction_does_not_count_as_a_settled_low(self):
        self.model.bonus=BonusResult('Fireball',1,(6,),(),{})
        pending=self.api.start_round('pending-low',asdict(Bets.from_numbers({1:990},base_bet=10)))['state']
        self.assertEqual(pending['balance'],'100')
        self.assertFalse(next(r for r in self.api.get_achievements()['achievements'] if r['id']=='comeback')['unlocked_at'])
        self.api.reveal_wheel('pending-low')
        self.assertFalse(next(r for r in self.api.get_achievements()['achievements'] if r['id']=='comeback')['unlocked_at'])
        settled=self.api.complete_round('pending-low')['state']
        self.assertEqual(settled['balance'],'59500')
        self.assertFalse(next(r for r in self.api.get_achievements()['achievements'] if r['id']=='comeback')['unlocked_at'])

    def test_comeback_remembers_the_settled_low_beyond_the_streak_window(self):
        self.model.bonus=None
        self.api.start_round('low',asdict(Bets.from_numbers({1:950},base_bet=10)))
        self.assertEqual(self.settle('low')['state']['balance'],'500')
        self.model.bonus=BonusResult('Fireball',1,(2,),(),{})
        for i in range(12):
            self.api.start_round(str(i),asdict(Bets.from_numbers({1:1},base_bet=10)))
            self.settle(str(i))
        self.assertTrue(all(r['balance_after']>500 for r in self.api._achievement_rounds))
        self.model.bonus=BonusResult('Fireball',1,(4939,),(),{})
        self.api.start_round('high',asdict(Bets.from_numbers({1:1},base_bet=10)))
        self.assertFalse(next(r for r in self.api.get_achievements()['achievements'] if r['id']=='comeback')['unlocked_at'])
        settled=self.settle('high')['state']
        self.assertEqual(settled['balance'],'50000')
        self.assertTrue(next(r for r in self.api.get_achievements()['achievements'] if r['id']=='comeback')['unlocked_at'])

    def test_new_game_clears_the_previous_saves_settled_low(self):
        self.model.bonus=None
        self.api.start_round('low',asdict(Bets.from_numbers({1:950},base_bet=10)))
        self.settle('low')
        self.api.new_game()
        self.model.bonus=BonusResult('Fireball',1,(6000,),(),{})
        self.api.start_round('fresh-high',asdict(Bets.from_numbers({1:1},base_bet=10)))
        self.settle('fresh-high')
        self.assertFalse(next(r for r in self.api.get_achievements()['achievements'] if r['id']=='comeback')['unlocked_at'])

    def test_achievement_funding_snapshots_stars_until_the_next_game(self):
        Achievements(self.temp.name).unlock({'win_300','leaf_5'},'2026-12-11T02:00:00+08:00','other.sqlite')
        current=self.api.get_state()['state']
        self.assertEqual((current['achievement_stars'],current['session_achievement_stars'],current['balance'],current['next_starting_balance']),(3,0,'10000','10750'))
        started=self.api.new_game()['state']
        self.assertEqual((started['starting_balance'],started['balance'],started['debt_limit'],started['balance_floor']),('10750','10750','31500','0'))
        enabled=self.api.enable_degenerate()['state']
        self.assertEqual((enabled['achievement_stars'],enabled['session_achievement_stars'],enabled['debt_limit'],enabled['balance_floor']),(4,3,'31500','-31500'))
        self.model.bonus=None
        for i in range(9):
            request=f'debt-{i}'
            self.assertTrue(self.api.start_round(request,asdict(Bets.from_numbers({1:500 if i<8 else 225},base_bet=10)))['ok'])
            ended=self.settle(request)['state']
        self.assertEqual(ended['balance'],'-31500')
        self.assertEqual(ended['last_round']['payload']['result']['details']['balance_floor'],-31500)
        self.assertTrue(next(row for row in self.api.get_achievements()['achievements'] if row['id']=='super_degenerate')['unlocked_at'])
        following=self.api.new_game()['state']
        self.assertEqual((following['session_achievement_stars'],following['balance'],following['debt_limit']),(11,'12750','35500'))

    def test_launch_skips_old_saves_until_manual_selection(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as other:
            with Session(other) as old:
                old.record_round('first',Bets.full(),ResolvedRound(WheelResult()))
                path=old.path
            with patch('pathlib.Path.glob',side_effect=AssertionError('unexpected scan')), patch('lightning_storm.app.read_session') as read:
                reopened=GameAPI(self.temp.name,model=FixedModel())
                reopened.new_game()
                reopened._window=Mock()
                reopened._window.create_file_dialog.side_effect=[None,(str(path),)]
                self.assertFalse(reopened.pick_save()['selected'])
                self.assertTrue(reopened.pick_save()['selected'])
                read.assert_not_called()
            try:
                self.assertEqual(reopened.get_history('picked')['name'],path.name)
                self.assertEqual(reopened.get_round('picked',1)['record']['sequence'],1)
                self.assertEqual(reopened.get_history('current')['summary']['rounds'],0)
            finally:
                reopened._close()

    def test_unqualified_new_game_and_close_discard_only_current_temporaries(self):
        first=self.api._session.path
        self.assertTrue(self.api.get_state()['state']['save_temporary'])
        self.api.enable_degenerate()
        self.api.new_game()
        self.assertFalse(first.exists())
        self.assertTrue(next(r for r in self.api.get_achievements()['achievements'] if r['id']=='degenerate')['unlocked_at'])
        second=self.api._session.path
        other=GameAPI(self.temp.name,model=FixedModel())
        self.assertTrue(second.exists())  # Another instance must not delete a live temporary.
        other._close()
        self.api._close()
        self.assertFalse(second.exists())

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.model = FixedModel(hot_spot([3]*108,[r*9+c for r in range(3) for c in range(3)]))
        self.api = GameAPI(self.temp.name, model=self.model, seed=42)
        self.api.new_game()
        self.bets = asdict(Bets.full())
    def settle(self, request_id, choice=0):
        response=self.api.reveal_wheel(request_id)
        self.assertTrue(response["ok"],response)
        if response["state"]["pending"]["phase"]=="choice":
            self.assertTrue(self.api.choose(request_id,choice)["ok"])
        return self.api.complete_round(request_id)

    def tearDown(self):
        self.api._close()
        self.temp.cleanup()

    def test_choices_hidden_pending_retries_do_not_redraw(self):
        state = self.api.start_round('one',self.bets)['state']
        self.assertNotIn('options',str(state['pending']))
        self.assertIsNone(state['last_round'])
        self.assertEqual(state['balance'],'9390')
        self.assertFalse(self.api.new_game()['ok'])
        self.assertFalse(self.api.start_round('other',self.bets)['ok'])
        self.api.start_round('one',self.bets)
        self.assertEqual(self.model.draws,1)
        self.assertFalse(self.api.choose('wrong',0)['ok'])
        self.assertFalse(self.api.complete_round('one')['ok'])
        self.assertFalse(self.api.choose('one',0)['ok'])
        self.api.reveal_wheel('one')
        self.assertFalse(self.api.choose('one',108)['ok'])
        presenting=self.api.choose('one',0)['state']
        self.assertEqual(presenting['pending']['phase'],'bonus')
        self.assertEqual(presenting['balance'],'9390')
        self.assertIsNone(presenting['last_round'])
        self.assertFalse(self.api.start_round('early',self.bets)['ok'])
        settled = self.api.complete_round('one')['state']
        self.assertEqual(self.api.complete_round('one')['state'],settled)
        self.assertEqual(settled['last_round']['payout'],120)
        self.assertEqual(len(settled['last_round']['payload']['result']['details']['options']),108)
        self.assertEqual(self.api.choose('one',0)['state']['balance'],settled['balance'])
        self.assertFalse(self.api.choose('one',1)['ok'])

    def test_credit_mode_reservation_limit_reset_and_pending_guard(self):
        self.model.bonus=None
        wager=asdict(Bets.from_numbers({1:4000},base_bet=10))
        self.assertFalse(self.api.start_round('normal',wager)['ok'])
        self.assertEqual(self.model.draws,0)
        self.assertTrue(self.api.enable_degenerate()['state']['degenerate_mode'])
        wager=asdict(Bets.from_numbers({1:500},base_bet=10))
        for i in range(7):
            self.api.start_round(f'credit-{i}',wager)
            self.settle(f'credit-{i}')
        state=self.api.start_round('credit',wager)['state']
        self.assertEqual(state['balance'],'-30000')
        self.assertFalse(self.api.enable_degenerate()['ok'])
        state=self.settle('credit')['state']
        self.assertEqual(state['balance'],'-30000')
        self.assertFalse(self.api.start_round('too-far',asdict(Bets.from_numbers({1:1},base_bet=10)))['ok'])
        self.assertEqual(self.model.draws,8)
        self.assertTrue(self.api.start_round('skip-debt',wager,True)['ok'])
        self.assertEqual(self.settle('skip-debt')['state']['balance'],'-30000')
        self.assertFalse(self.api.new_game()['state']['degenerate_mode'])

    def test_storm_prechoice_board_contains_no_strike_answers(self):
        self.model.bonus=lightning_storm([400,30,50,200,15,20,100,10],[2,3,5],
                                        [([1],0),([2],1),([3],2)],boost=2)
        pending=self.api.start_round('storm-board',self.bets)['state']['pending']
        self.assertEqual(tuple(pending['board']['regulars']),(400,30,50,200,15,20,100,10))
        self.assertEqual(tuple(pending['board']['globals']),(2,3,5))
        self.assertNotIn('options',str(pending))
        self.assertNotIn('events',pending['board'])

    def test_random_choice_method_is_saved_and_retry_cannot_change_it(self):
        self.api.start_round('random',self.bets);self.api.reveal_wheel('random')
        self.assertFalse(self.api.choose('random',0,'unknown')['ok'])
        self.assertTrue(self.api.choose('random',0,'random')['ok'])
        self.assertFalse(self.api.choose('random',0,'manual')['ok'])
        response=self.api.complete_round('random')
        self.assertEqual(response['state']['last_round']['payload']['result']['details']['choice_method'],'random')
        self.assertTrue(self.api.choose('random',0,'random')['ok'])
        self.assertFalse(self.api.choose('random',0,'manual')['ok'])

    def test_csv_failure_does_not_repeat_settlement_and_can_recover(self):
        self.model.bonus=fireball([500]*149,[0])
        self.api.start_round('csv-recovery',self.bets);self.api.reveal_wheel('csv-recovery')
        with patch.object(self.api._achievements,'_write',side_effect=OSError('simulated CSV failure')):
            self.assertFalse(self.api.complete_round('csv-recovery')['ok'])
        state=self.api.get_state()['state']
        self.assertIsNone(state['pending']);self.assertEqual(state['completed_rounds'],1)
        self.assertEqual(self.api.complete_round('csv-recovery')['state']['balance'],state['balance'])
        recovered=Achievements(self.temp.name);recovered.reconcile()
        self.assertTrue(next(r for r in recovered.public() if r['id']=='win_500')['unlocked_at'])

    def test_achievement_unlocks_persist_across_new_games(self):
        self.api.enable_degenerate()
        self.assertTrue(self.api.new_game()['ok'])
        self.assertFalse(self.api.get_state()['state']['degenerate_mode'])
        achievement=next(r for r in self.api.get_achievements()['achievements'] if r['id']=='degenerate')
        self.assertTrue(achievement['unlocked_at'])

    def test_leaf_waits_for_completion_and_retries_are_safe(self):
        self.model.bonus=None
        self.api.start_round('leaf',self.bets)
        self.assertEqual(self.api.get_state()['state']['pending']['phase'],'wheel')
        self.assertFalse(self.api.complete_round('leaf')['ok'])
        revealed=self.api.reveal_wheel('leaf')['state']
        self.assertEqual(revealed['pending']['phase'],'bonus')
        self.assertIn('presentation',revealed['pending'])
        self.assertEqual(revealed['balance'],'9390')
        self.assertFalse(self.api.start_round('early',self.bets)['ok'])
        settled=self.api.complete_round('leaf')['state']
        self.assertEqual(settled['balance'],'9390')
        self.assertEqual(self.api.complete_round('leaf')['state'],settled)

    def test_pending_wager_is_reserved_once_and_payout_added_at_completion(self):
        started=self.api.start_round('reserved',self.bets)['state']
        self.assertEqual(started['balance'],'9390')
        self.assertEqual(self.api.start_round('reserved',self.bets)['state']['balance'],'9390')
        self.assertEqual(self.api.get_state()['state']['balance'],'9390')
        settled=self.settle('reserved')['state']
        self.assertEqual(settled['balance'],'9510')
        archive=read_session(self.api._session.path)
        self.assertEqual(archive['session']['balance'],9510)
        self.assertEqual(len(archive['rounds']),1)
        self.assertEqual(archive['rounds'][0]['balance_before'],10000)
        self.assertEqual(archive['rounds'][0]['total_bet'],610)

    def test_recent_rounds_are_limited_to_ten_and_reset_for_new_game(self):
        self.model.bonus=None
        bets=asdict(Bets.from_numbers({1:1}))
        for i in range(13):
            self.api.start_round(str(i),bets)
            self.settle(str(i))
        state=self.api.get_state()['state']
        self.assertEqual(state['completed_rounds'],13)
        self.assertEqual([r['sequence'] for r in state['recent_rounds']],list(range(4,14)))
        self.assertTrue(all(r['net']==-20 and r['payout_base_units']==0 for r in state['recent_rounds']))
        fresh=self.api.new_game()['state']
        self.assertEqual(fresh['completed_rounds'],0)
        self.assertEqual(fresh['recent_rounds'],[])

    def test_recent_multiplier_uses_effective_stake_including_both_chasers(self):
        self.model.bonus=lightning_storm([5,15,25,5,10,20,30,50],[2,3,5],[([0],1),([1],0),([1,2],2)],boost=2)
        bets=asdict(Bets.from_numbers({1:2},storm_chaser=1,x_chaser=2))
        self.api.start_round('effective',bets)
        state=self.settle('effective',0)['state']
        record=state['last_round'];recent=state['recent_rounds'][-1]
        self.assertEqual((record['effective_stake'],record['payout']),(100,3000))
        self.assertEqual(recent['display_multiplier'],30)
        self.assertTrue(recent['participated'])

    def test_skipped_observation_is_random_option_persisted_without_payout(self):
        self.api.start_round('skip',self.bets,True)
        state=self.settle('skip')['state']
        record=state['last_round'];details=record['payload']['result']['details']
        recent=state['recent_rounds'][-1]
        self.assertEqual(recent['display_multiplier'],details['options'][details['observation_choice']])
        self.assertEqual(details['observation_multiplier'],recent['display_multiplier'])
        self.assertFalse(recent['participated'])
        self.assertEqual((record['payout'],state['balance']),(0,'10000'))
        self.assertEqual(self.api.get_state()['state']['recent_rounds'],state['recent_rounds'])
        saved=read_session(self.api._session.path)['rounds'][0]['payload']['result']['details']
        self.assertEqual(saved['observation_multiplier'],recent['display_multiplier'])

    def test_uncovered_paid_round_is_not_participating_but_keeps_observed_option(self):
        self.api.start_round('miss',asdict(Bets.from_numbers({2:1})))
        state=self.settle('miss')['state']
        recent=state['recent_rounds'][-1]
        self.assertFalse(recent['participated'])
        self.assertFalse(recent['skipped'])
        self.assertIn(recent['display_multiplier'],self.model.bonus.options)
        self.assertEqual(state['balance'],'9980')

    def test_language_preference_is_validated_and_survives_restart(self):
        from types import SimpleNamespace
        titles=[]
        self.api._window=SimpleNamespace(set_title=titles.append)
        for language in ('zh-Hans','zh-Hant','en','es'):
            self.assertEqual(self.api.set_language(language)['state']['language'],language)
            self.assertEqual(titles[-1],WINDOW_TITLES[language])
        self.assertFalse(self.api.set_language('unsupported')['ok'])
        reopened=GameAPI(self.temp.name,model=FixedModel())
        self.assertEqual(reopened.get_state()['state']['language'],'es')
        reopened._close()

    def test_selected_choice_survives_close_during_presentation(self):
        for i in range(9):
            self.api.start_round('seed-'+str(i),asdict(Bets.from_numbers({2:1})));self.settle('seed-'+str(i))
        self.api.start_round('chosen',self.bets)
        self.api.reveal_wheel('chosen')
        self.api.choose('chosen',10)
        path=self.api._session.path
        self.api._close()
        rounds=read_session(path)['rounds']
        self.assertEqual(len(rounds),10)
        self.assertEqual(rounds[-1]['payload']['result']['details']['choice'],10)

    def test_concurrent_completion_only_commits_once(self):
        self.api.start_round('same',self.bets)
        self.api.reveal_wheel('same')
        self.api.choose('same',0)
        with ThreadPoolExecutor(max_workers=8) as pool:
            responses=list(pool.map(lambda _:self.api.complete_round('same'),range(8)))
        self.assertTrue(all(r['ok'] for r in responses))
        self.assertEqual(len(read_session(self.api._session.path)['rounds']),1)
        self.assertEqual(self.model.draws,1)

    def test_concurrent_start_only_generates_one_outcome(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            responses = list(pool.map(lambda _: self.api.start_round('same',self.bets),range(8)))
        self.assertTrue(all(r['ok'] for r in responses))
        self.assertEqual(self.model.draws,1)

    def test_skip_process_reveals_without_money_and_limits(self):
        for i in range(5):
            response=self.api.start_round(str(i),self.bets,True)
            self.assertTrue(response['ok'])
            response=self.settle(str(i))
        self.assertFalse(response['state']['can_skip'])
        self.assertFalse(self.api.start_round('sixth',self.bets,True)['ok'])
        self.assertEqual(response['state']['last_round']['payout'],0)
        self.assertEqual(response['state']['balance'],'10000')
        self.assertIsNone(response['state']['pending'])

    def test_validation_happens_before_draw_and_close_autosettles(self):
        self.assertFalse(self.api.start_round('broke',asdict(Bets.full(1000)))['ok'])
        self.assertEqual(self.model.draws,0)
        for i in range(9):
            self.api.start_round('seed-'+str(i),asdict(Bets.from_numbers({2:1})));self.settle('seed-'+str(i))
        self.api.start_round('one',self.bets)
        path=self.api._session.path
        self.api._close()
        archive=read_session(path)
        self.assertEqual(len(archive['rounds']),10)
        self.assertTrue(archive['rounds'][-1]['payload']['result']['details']['automatic_choice_on_close'])

    def test_storm_choices_and_string_units(self):
        self.model.bonus=lightning_storm([100,15,25,5,10,20,30,50],[3,2,5],[([0],0),([1],1),([1,2],2)])
        self.bets['numbers']=['1']*20
        self.api.start_round('storm',self.bets)
        r=self.settle('storm',2)['state']['last_round']
        self.assertEqual(r['payout'],8000)
        self.assertEqual(r['payout_base_units'],400)
        self.assertEqual(transport({'balance':10**25})['balance'],str(10**25))

    def test_sector_matches_number_and_features_survive_new_session(self):
        initial = self.api.get_state()['state']['wheel_features']
        self.api.start_round('one',self.bets)
        self.assertEqual(self.api.get_state()['state']['pending']['sector'],0)
        record = self.settle('one')['state']['last_round']
        self.assertEqual(record['payload']['result']['details']['wheel_sector'],0)
        self.api.new_game()
        self.assertEqual(self.api.get_state()['state']['wheel_features'],initial)

    def test_leaf_sector_is_one_of_nineteen_leaf_positions(self):
        self.model.bonus=None
        for i in range(10):
            self.api.start_round(str(i),self.bets,i%2==0)
            r=self.settle(str(i))['state']['last_round']
            self.assertIn(r['payload']['result']['details']['wheel_sector'],range(1,39,2))

    def test_chasers_place_temporary_stakes_on_all_covered_numbers(self):
        self.model.bonus=lightning_storm([100,15,25,5,10,20,30,50],[3,2,5],[([0],0),([1],1),([1,2],2)])
        self.api.start_round('cover',self.bets)
        record=self.settle('cover')['state']['last_round']
        details=record['payload']['result']['details']
        self.assertEqual(details['chaser_coverage'],{'storm':[1],'x':[2]})
        self.assertEqual(details['temporary_number_stakes'][:3],[40,40,20])
        self.assertEqual(record['total_bet'],610)
        self.assertEqual(record['effective_stake'],details['temporary_number_stakes'][0])

    def test_animation_sector_uses_shuffled_number_order(self):
        self.model.number_order=tuple(reversed(range(1,21)))
        response=self.api.start_round('permutation',self.bets)['state']
        self.assertEqual(response['pending']['sector'],38)
        record=self.settle('permutation')['state']['last_round']
        details=record['payload']['result']['details']
        self.assertEqual(details['wheel_number_order'][details['wheel_sector']//2],1)

    def test_storm_and_x_temporary_bets_overlap_and_merge_once(self):
        self.model.bonus=lightning_storm([100,15,25,5,10,20,30,50],[3,2,5],[([0],0),([1],1),([1,2],2)],boost=2)
        self.api.start_round('overlap',self.bets)
        record=self.settle('overlap')['state']['last_round']
        details=record['payload']['result']['details']
        self.assertEqual(details['chaser_coverage'],{'storm':[1],'x':[1,2]})
        self.assertEqual(details['temporary_number_stakes'][0],60)
        self.assertEqual((record['total_bet'],record['effective_stake'],record['payout']),(610,60,36000))


if __name__=='__main__':
    unittest.main()
