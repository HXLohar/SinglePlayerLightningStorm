from dataclasses import asdict
from pathlib import Path
import csv
import tempfile
import unittest

from lightning_storm.achievements import Achievements, eligible
from lightning_storm.bonuses import battery_charger, hot_spot, lightning_storm
from lightning_storm.core import Bets, ResolvedRound, Session, WheelResult


def record(bonus=None, choice=0, *, value=500, name='Fireball', number=1, boost=1,
           method='manual', skipped=False, bets=None, balance=10000, sequence=1):
    bets=bets or Bets.full()
    wheel=WheelResult(number,bonus.bonus if bonus else name,bonus.boost if bonus else boost) if number else WheelResult()
    result=bonus.resolved(wheel,choice) if bonus else ResolvedRound(wheel,value if number else None)
    result.details['choice_method']=method
    effective=0 if skipped else bets.effective_stake(wheel)
    cost=0 if skipped else bets.cost;payout=effective*(result.multiplier or 0)
    return {'sequence':sequence,'settled_at':'2026-12-11T02:00:00+08:00','skipped':skipped,
            'total_bet':cost,'effective_stake':effective,'payout':payout,'net':payout-cost,
            'balance_before':balance+cost-payout,'balance_after':balance,
            'payload':{'bets':asdict(bets),'result':asdict(result)}}


class AchievementTests(unittest.TestCase):
    def test_comeback_boundaries_and_mode(self):
        r=record(balance=50000)
        details=r['payload']['result']['details'];details['settled_low_before']=500
        self.assertTrue(eligible('comeback','',[r],False))
        self.assertFalse(eligible('comeback','',[r],True))
        details['settled_low_before']=501
        self.assertFalse(eligible('comeback','',[r],False))
        details['settled_low_before']=500;r['balance_after']=49999
        self.assertFalse(eligible('comeback','',[r],False))
        r['balance_after']=50000;r['skipped']=True
        self.assertFalse(eligible('comeback','',[r],False))

    def test_comeback_recovery_scans_a_full_legacy_ledger_without_writing_it(self):
        with tempfile.TemporaryDirectory() as directory:
            with Session(directory) as session:
                session.record_round('low',Bets.from_numbers({1:950},base_bet=10),ResolvedRound(WheelResult()))
                for i in range(12):
                    session.record_round(str(i),Bets.from_numbers({1:1},base_bet=10),ResolvedRound(WheelResult(1,'Fireball'),2))
                session.record_round('high',Bets.from_numbers({1:1},base_bet=10),ResolvedRound(WheelResult(1,'Fireball'),4939))
                path=session.path
            original=path.read_bytes();store=Achievements(directory);store.reconcile()
            self.assertTrue(next(r for r in store.public() if r['id']=='comeback')['unlocked_at'])
            self.assertEqual(path.read_bytes(),original)

    def test_comeback_recovery_does_not_combine_two_saves(self):
        with tempfile.TemporaryDirectory() as directory:
            with Session(directory) as first:
                first.record_round('low',Bets.from_numbers({1:950},base_bet=10),ResolvedRound(WheelResult()))
            with Session(directory) as second:
                second.record_round('high',Bets.from_numbers({1:1},base_bet=10),ResolvedRound(WheelResult(1,'Fireball'),6000))
            store=Achievements(directory);store.reconcile()
            self.assertFalse(next(r for r in store.public() if r['id']=='comeback')['unlocked_at'])

    def test_catalog_wording_updates_preserve_existing_unlocks(self):
        with tempfile.TemporaryDirectory() as directory:
            store=Achievements(directory)
            store.unlock({'leaf_5'},'2026-12-11T02:00:00+08:00','original.sqlite',5)
            store.path.write_text(store.path.read_text(encoding='utf-8-sig').replace('BadBeat','Evo Leaf'),encoding='utf-8-sig')
            updated=Achievements(directory)
            row=next(row for row in updated.public() if row['id']=='leaf_5')
            self.assertEqual(row['save_name'],'original.sqlite')
            self.assertTrue(row['unlocked_at'])
            self.assertNotIn('Evo Leaf',updated.path.read_text(encoding='utf-8-sig'))

    def test_progress_cannot_overwrite_the_bundled_catalog(self):
        import lightning_storm.achievements as module
        with self.assertRaises(ValueError):Achievements(Path(module.__file__).parent)

    def test_bankroll_tiers_and_legacy_unlocks_migrate_by_proven_amount(self):
        targets=(30000,100000,250000,1000000,5000000,20000000)
        for old_target in (100000,1000000,10000000,100000000):
            with tempfile.TemporaryDirectory() as directory:
                store=Achievements(directory)
                tiers=[row for row in store.catalog if row['rule']=='bankroll']
                self.assertEqual(tuple(int(row['target']) for row in tiers),targets)
                self.assertEqual(tuple(int(row['stars']) for row in tiers),tuple(range(2,8)))
                legacy=dict(tiers[0],id='bankroll_I',target=str(old_target),unlocked_at='2026-12-11T02:00:00+08:00',save_name='old.sqlite',round_sequence='8')
                store._write([legacy])
                updated=Achievements(directory)
                earned=[row for row in updated.public() if row['unlocked_at']]
                self.assertEqual({int(row['target']) for row in earned},{n for n in targets if n<=old_target})
                self.assertTrue(all(row['save_name']=='old.sqlite' and row['round_sequence']=='8' for row in earned))
                self.assertEqual(updated.count,len(earned))
                self.assertEqual(updated.total_stars,sum(row['stars'] for row in earned))
                self.assertEqual(updated.public(),Achievements(directory).public())

    def test_near_miss_uses_physical_neighbors_and_requires_a_paid_badbeat(self):
        for sector in (1,19,37):
            for order in (list(range(1,21)),list(reversed(range(1,21)))):
                r=record(number=None)
                assignments=[['Fireball',1] for _ in range(20)]
                left,right=order[sector//2:sector//2+2]
                assignments[left-1][1]=2;assignments[right-1][1]=50
                details=r['payload']['result']['details']
                details.update(wheel_sector=sector,wheel_number_order=order,wheel_assignments=assignments)
                self.assertTrue(eligible('near_miss','',[r],False))
                r['skipped']=True
                self.assertFalse(eligible('near_miss','',[r],False))
                r['skipped']=False;assignments[left-1][1]=1
                self.assertFalse(eligible('near_miss','',[r],False))
                assignments[left-1][1]=2;assignments[right-1][1]=1
                self.assertFalse(eligible('near_miss','',[r],False))
                assignments[right-1][1]=50;details['wheel_sector']=sector-1
                self.assertFalse(eligible('near_miss','',[r],False))
                details['wheel_sector']=sector;r['payload']['result']['wheel']['number']=1
                self.assertFalse(eligible('near_miss','',[r],False))
        self.assertFalse(eligible('near_miss','',[record(number=None)],False))

    def test_near_miss_recovers_from_a_committed_ledger(self):
        with tempfile.TemporaryDirectory() as directory:
            result=ResolvedRound(WheelResult())
            result.details.update(wheel_sector=1,wheel_number_order=list(range(1,21)),
                                  wheel_assignments=[['Fireball',2],['HotSpot',5]]+[['Fireball',1]]*18)
            with Session(directory) as session:
                session.record_round('near-miss',Bets.full(),result)
            store=Achievements(directory);store.reconcile()
            row=next(row for row in store.public() if row['id']=='near_miss')
            self.assertEqual(row['stars'],2)
            self.assertTrue(row['unlocked_at'])

    def test_catalog_translations_ids_difficulty_and_cross_save_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            a=Achievements(directory);b=Achievements(directory)
            self.assertEqual(len(a.catalog),36)
            for row in a.catalog:
                for language in ('zh_Hans','zh_Hant','en','es'):
                    self.assertTrue(row['name_'+language]);self.assertTrue(row['description_'+language])
            same=[r for r in a.catalog if r['name_zh_Hant']=='雙喜臨門']
            self.assertEqual({r['id'] for r in same},{'double500','both_chasers'})
            self.assertEqual(next(r['stars'] for r in a.catalog if r['id']=='same_number'),'4')
            public=a.public()
            self.assertEqual([r['stars'] for r in public],sorted(r['stars'] for r in public))
            self.assertEqual(next(r['stars'] for r in public if r['id']=='comeback'),5)
            maximum=[r for r in public if r['rule']=='maximum']
            self.assertEqual(len(maximum),5)
            self.assertTrue(all(r['name_en'].startswith('MAX WIN — ') and r['name_es'].startswith('MAX WIN — ') for r in maximum))
            a.record([record(value=300)],False,'first.sqlite')
            b.unlock({'degenerate'},'2026-12-11T02:01:00+08:00','second.sqlite')
            rows={r['id']:r for r in Achievements(directory).public()}
            self.assertTrue(rows['win_300']['unlocked_at']);self.assertTrue(rows['degenerate']['unlocked_at'])
            self.assertEqual(rows['win_300']['save_name'],'first.sqlite')
            with a.path.open(encoding='utf-8-sig',newline='') as source:
                self.assertEqual(len(list(csv.DictReader(source))),36)

    def test_multiplier_and_cash_thresholds_and_maximum_bonuses(self):
        for target in (300,500,1000,2000,3000,5000):
            self.assertTrue(eligible('multiplier',str(target),[record(value=target)],False))
            self.assertFalse(eligible('multiplier',str(target),[record(value=target-1)],False))
        for target in (30000,100000,250000,1000000,5000000,20000000):
            self.assertTrue(eligible('bankroll',str(target),[record(balance=target)],False))
            self.assertFalse(eligible('bankroll',str(target),[record(balance=target-1)],False))
            self.assertFalse(eligible('bankroll',str(target),[record(balance=target,skipped=True)],False))
            self.assertFalse(eligible('bankroll',str(target),[record(balance=target)],True))
        for name in ('BatteryCharger','MonsterMash','Fireball','HotSpot','StormBonus'):
            cap=20000 if name=='StormBonus' else 10000
            self.assertTrue(eligible('maximum',name,[record(name=name,value=cap)],False))
            self.assertFalse(eligible('maximum',name,[record(name=name,value=cap,skipped=True)],False))
        r=record(value=500)
        self.assertLess(r['payout']/r['total_bet'],500)
        self.assertTrue(eligible('multiplier','500',[r],False))
        self.assertTrue(eligible('debt','',[record(number=None,balance=-30000)],True))
        self.assertFalse(eligible('debt','',[record(number=None,balance=-29999)],True))

    def test_battery_paths_boosts_and_legacy_missing_details(self):
        bad=battery_charger([('Regular',2),('Global',2)]+[('Regular',5)]*8,['green'])
        self.assertTrue(eligible('bad_battery','',[record(bad)],False))
        boosted=battery_charger(bad.metadata['batteries'],['green'],boost=2)
        self.assertFalse(eligible('bad_battery','',[record(boosted)],False))
        good=battery_charger([('Global',2),('Regular',100)]+[('Regular',5)]*8,['green','green'],boost=3)
        self.assertTrue(eligible('good_battery','',[record(good)],False))
        no_double=battery_charger(good.metadata['batteries'],['red','green'],boost=3)
        self.assertFalse(eligible('good_battery','',[record(no_double)],False))
        self.assertFalse(eligible('good_battery','',[record(name='BatteryCharger')],False))

    def test_manual_random_unique_peak_and_double_area(self):
        board=[3]*108;board[0]=100
        bonus=hot_spot(board,[r*9+c for r in range(3) for c in range(3)])
        self.assertTrue(eligible('eagle','',[record(bonus,method='manual')],False))
        self.assertFalse(eligible('eagle','',[record(bonus,method='random')],False))
        self.assertTrue(eligible('coincidence','',[record(bonus,method='random')],False))
        self.assertFalse(eligible('coincidence','',[record(bonus,method='manual')],False))
        board[1]=100;tie=hot_spot(board,bonus.metadata['doubled_cells'])
        self.assertFalse(eligible('eagle','',[record(tie)],False))
        self.assertTrue(eligible('coincidence','',[record(tie,method='random')],False))
        missing=record(bonus);missing['payload']['result']['details'].pop('choice_method')
        self.assertFalse(eligible('eagle','',[missing],False))

    def test_selected_storm_top_chasers_and_fifty_boost(self):
        bonus=lightning_storm([400,30,50,200,15,20,100,10],[2,3,5],[([0],None),([1],None),([2],None)],boost=2)
        self.assertTrue(eligible('storm_top','',[record(bonus,0)],False))
        self.assertFalse(eligible('storm_top','',[record(bonus,1)],False))
        self.assertTrue(eligible('both_chasers','',[record(bonus)],False))
        self.assertFalse(eligible('both_chasers','',[record(bonus,bets=Bets.from_numbers({1:1}))],False))
        self.assertTrue(eligible('boost50','',[record(boost=50)],False))
        self.assertFalse(eligible('boost50','',[record(boost=50,bets=Bets.from_numbers({2:1}))],False))

    def test_streaks_break_on_other_rounds_skips_or_nonparticipation(self):
        storm=record(name='StormBonus');leaf=record(number=None);win=record(value=500)
        self.assertTrue(eligible('chain_storm','',[storm,storm],False))
        self.assertFalse(eligible('chain_storm','',[storm,leaf,storm],False))
        self.assertTrue(eligible('double500','',[win,win],False))
        self.assertFalse(eligible('double500','',[win,record(value=499)],False))
        self.assertTrue(eligible('same_number','',[record(number=7)]*3,False))
        self.assertFalse(eligible('same_number','',[record(number=7),record(number=8),record(number=7)],False))
        for count in (5,7,10):
            self.assertTrue(eligible('leaf_streak',str(count),[leaf]*count,False))
            self.assertFalse(eligible('leaf_streak',str(count),[leaf]*(count-1)+[record(number=None,skipped=True)],False))
        self.assertTrue(eligible('prophet','',[record(number=None,skipped=True)]*5,False))
        self.assertFalse(eligible('prophet','',[record(number=None,skipped=True)]*4+[leaf],False))

    def test_reconcile_recovers_committed_rounds_but_streaks_do_not_cross_saves(self):
        with tempfile.TemporaryDirectory() as directory:
            for i in range(2):
                with Session(directory) as session:
                    for n in range(3):session.record_round(str(n),Bets.full(),ResolvedRound(WheelResult()))
                    if i==1:session.record_round('win',Bets.from_numbers({1:1}),ResolvedRound(WheelResult(1,'Fireball'),500))
            store=Achievements(directory);store.reconcile();rows={r['id']:r for r in store.public()}
            self.assertTrue(rows['win_500']['unlocked_at']);self.assertFalse(rows['leaf_5']['unlocked_at'])
            self.assertFalse(store.reconcile())

    def test_bad_decision_uses_the_saved_random_choice_not_the_board_maximum(self):
        self.assertTrue(eligible('bad_decision','1000',[record(value=1000,skipped=True)],False))
        self.assertFalse(eligible('bad_decision','1000',[record(value=999,skipped=True)],False))
        self.assertFalse(eligible('bad_decision','1000',[record(value=1000)],False))
        self.assertFalse(eligible('bad_decision','1000',[record(number=None,skipped=True)],False))
        board=[3]*108;board[0]=1000
        bonuses=[hot_spot(board,[r*9+c for r in range(3) for c in range(3)]),
                 lightning_storm([400,30,50,200,15,20,100,10],[2,3,5],[([0],2),([7],None),([1],0)])]
        for bonus in bonuses:
            r=record(bonus,skipped=True)
            details=r['payload']['result']['details']
            self.assertFalse(eligible('bad_decision','1000',[r],False))
            details['observation_choice']=0
            self.assertTrue(eligible('bad_decision','1000',[r],False))
            details['observation_choice']=1
            self.assertFalse(eligible('bad_decision','1000',[r],False))
            self.assertEqual(r['payout'],0)

    def test_bad_decision_recovers_from_a_skipped_ledger(self):
        with tempfile.TemporaryDirectory() as directory:
            with Session(directory) as session:
                session.record_round('skipped-win',Bets.full(),ResolvedRound(WheelResult(1,'Fireball'),1000),skipped=True)
            store=Achievements(directory);store.reconcile()
            row=next(row for row in store.public() if row['id']=='bad_decision')
            self.assertTrue(row['unlocked_at'])

    def test_super_degenerate_recovery_uses_the_saved_scaled_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            with Session(directory,achievement_stars=2) as session:
                session.enable_degenerate()
                for i in range(9):session.record_round(f'before-limit-{i}',Bets.from_numbers({1:500 if i<8 else 50},base_bet=10),ResolvedRound(WheelResult()))
                store=Achievements(directory);store.reconcile()
                self.assertFalse(next(row for row in store.public() if row['id']=='super_degenerate')['unlocked_at'])
                session.record_round('limit',Bets.from_numbers({1:100},base_bet=10),ResolvedRound(WheelResult()))
            store.reconcile()
            self.assertTrue(next(row for row in store.public() if row['id']=='super_degenerate')['unlocked_at'])

    def test_skips_only_unlock_explicit_skip_achievements(self):
        with tempfile.TemporaryDirectory() as directory:
            store=Achievements(directory)
            r=record(value=10000,boost=50,balance=100000000,skipped=True)
            for row in store.catalog:
                self.assertEqual(eligible(row['rule'],row['target'],[r],True),row['rule']=='bad_decision',row['id'])
