from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import math
import sqlite3
from pathlib import Path
import tempfile
import unittest

from lightning_storm import BASE_BETS, Bets, ResolvedRound, Session, WheelResult, read_session

LEAF = ResolvedRound(WheelResult())


class CoreTests(unittest.TestCase):
    def test_star_funding_and_debt_limit_are_persisted_and_enforced(self):
        with Session(self.temp.name,achievement_stars=3) as session:
            self.assertEqual((session.starting_balance,session.balance,session.debt_limit),(10750,10750,31500))
            self.assertEqual(session.balance_floor,0)
            session.enable_degenerate()
            for i in range(9):session.record_round(f'limit-{i}',Bets.from_numbers({1:500 if i<8 else 225},base_bet=10),LEAF)
            self.assertEqual(session.balance,-31500)
            with self.assertRaisesRegex(ValueError,'balance'):
                session.record_round('over',Bets.from_numbers({1:1},base_bet=10),LEAF)
            saved=read_session(session.path)['session']
            self.assertEqual((saved['achievement_stars'],saved['starting_balance'],saved['debt_limit'],saved['balance_floor']),(3,10750,31500,-31500))
        for stars in (-1,True,1.5):
            with self.assertRaises(ValueError):Session(self.temp.name,achievement_stars=stars)

    def test_peak_retention_is_twice_the_actual_opening_bankroll(self):
        with Session(self.temp.name,achievement_stars=40,temporary=True) as short:
            path=short.path
            self.assertEqual(short.balance,20000)
            self.assertTrue(short.temporary)
            short.record_round('loss',Bets.from_numbers({1:1},base_bet=10),LEAF)
            self.assertTrue(short.temporary)
        self.assertFalse(path.exists())
        with Session(self.temp.name,achievement_stars=40,temporary=True) as kept:
            path=kept.path
            kept.record_round('double',Bets.from_numbers({1:1},base_bet=10),ResolvedRound(WheelResult(1,'Fireball'),2001))
            self.assertEqual(kept.balance,40000)
            self.assertFalse(kept.temporary)
            kept.record_round('below',Bets.from_numbers({1:1},base_bet=10),LEAF)
            self.assertFalse(kept.temporary)
        self.assertTrue(path.exists())

    def test_legacy_saves_without_star_funding_fields_remain_readable(self):
        with Session(self.temp.name) as legacy:
            legacy.enable_degenerate()
            legacy._db.execute('ALTER TABLE session DROP COLUMN achievement_stars')
            legacy._db.execute('ALTER TABLE session DROP COLUMN debt_limit')
            legacy._db.commit()
            path=legacy.path
        saved=read_session(path)['session']
        self.assertEqual((saved['starting_balance'],saved['achievement_stars'],saved['debt_limit'],saved['balance_floor']),(10000,0,30000,-30000))

    def test_temporary_saves_discard_unqualified_and_keep_ten_rounds(self):
        with Session(self.temp.name,temporary=True) as short:
            short_path=short.path
            for i in range(9):short.record_round(str(i),Bets.from_numbers({1:1}),LEAF)
            self.assertTrue(short.temporary)
        self.assertFalse(short_path.exists())
        with Session(self.temp.name,temporary=True) as enough:
            kept_path=enough.path
            for i in range(10):enough.record_round(str(i),Bets.from_numbers({1:1}),LEAF,skipped=i!=5)
            self.assertFalse(enough.temporary)
        self.assertTrue(kept_path.exists())

    def test_temporary_save_retains_the_peak_even_after_later_losses(self):
        with Session(self.temp.name,temporary=True) as session:
            path=session.path
            session.record_round('peak',Bets.from_numbers({1:1}),ResolvedRound(WheelResult(1,'Fireball'),501))
            self.assertEqual(session.balance,20000)
            self.assertFalse(session.temporary)
            session.record_round('loss',Bets.from_numbers({1:1}),LEAF)
            self.assertEqual(session.balance,19980)
            self.assertFalse(session.temporary)
        self.assertTrue(path.exists())

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.session = Session(self.temp.name)

    def tearDown(self):
        self.session.close()
        self.temp.cleanup()

    def paid(self, name):
        return self.session.record_round(name, Bets.from_numbers({1: 1}), LEAF)

    def skip(self, name):
        return self.session.record_round(name, Bets.full(), LEAF, skipped=True)

    def test_all_denominations_have_exact_chaser_costs(self):
        for base in BASE_BETS:
            self.assertEqual(Bets.full(base).cost*10, base*305)
        self.assertEqual(Bets.full().cost, 610)

    def test_degenerate_credit_floor_persists_and_skips_work_in_debt(self):
        self.session.enable_degenerate()
        wager=Bets.from_numbers({1:500},base_bet=10)
        for i in range(7):self.session.record_round(f'credit-{i}',wager,LEAF)
        record=self.session.record_round('credit-limit',wager,LEAF)
        self.assertEqual((record['total_bet'],self.session.balance),(5000,-30000))
        self.assertEqual(self.session.record_round('credit-limit',wager,LEAF),record)
        with self.assertRaises(ValueError):
            self.session.record_round('over-limit',Bets.from_numbers({1:1},base_bet=10),LEAF)
        self.skip('skip-in-debt')
        self.assertEqual(self.session.balance,-30000)
        archive=read_session(self.session.path)
        self.assertEqual(archive['session']['balance_floor'],-30000)
        self.assertTrue(archive['session']['degenerate_activated_at'])

    def test_degenerate_debt_can_be_repaid_by_a_win(self):
        self.session.enable_degenerate()
        self.session.record_round('loss',Bets.from_numbers({1:1000},base_bet=10),LEAF)
        self.session.record_round('loss-debt',Bets.from_numbers({1:1},base_bet=10),LEAF)
        win=ResolvedRound(WheelResult(1,'Fireball'),30)
        self.session.record_round('win',Bets.from_numbers({1:1},base_bet=10),win)
        self.assertEqual(self.session.balance,280)

    def test_archives_before_credit_mode_remain_readable(self):
        self.paid('legacy-round')
        self.session.close()
        with closing(sqlite3.connect(self.session.path)) as db:
            db.execute('ALTER TABLE session DROP COLUMN balance_floor')
            db.execute('ALTER TABLE session DROP COLUMN degenerate_activated_at')
        archive=read_session(self.session.path)
        self.assertEqual(archive['session']['balance_floor'],0)
        self.assertEqual(archive['session']['balance'],9980)
        self.assertEqual(Bets.from_numbers({5: 5, 7: 6}).cost, 220)

    def test_invalid_bets_and_leaf_bets_are_rejected(self):
        for arguments in [dict(base_bet=30), dict(storm_chaser=-1), dict(x_chaser=True), dict(numbers=(1,)*19)]:
            with self.assertRaises(ValueError):
                Bets(**arguments)
        for number in [0, 21, 'Leaf', True]:
            with self.assertRaises(ValueError):
                Bets.from_numbers({number: 1})

    def test_all_chaser_collisions_merge_stake_once(self):
        bets = Bets.from_numbers({5: 5}, storm_chaser=2, x_chaser=3)
        result = ResolvedRound(WheelResult(5, 'StormBonus', 4), 100, {'offers': [100, 50, 40]})
        record = self.session.record_round('collision', bets, result)
        self.assertEqual(record['total_bet'], 676)
        self.assertEqual(record['effective_stake'], 200)
        self.assertEqual(record['payout'], 20000)  # Final multiplier already includes the wheel boost.
        self.assertEqual(record['payout_base_units'], 1000)
        self.assertAlmostEqual(record['payout_total_bet_multiple'], 20000/676)
        self.assertEqual(self.session.balance, 29324)

    def test_leaf_loses_all_number_and_chaser_stakes(self):
        record = self.session.record_round('leaf', Bets.full(), LEAF)
        self.assertEqual((record['payout'], record['balance_after']), (0, 9390))

    def test_missed_number_can_be_observed_without_player_choice(self):
        result = ResolvedRound(WheelResult(7, 'HotSpot'), details={'board': [3]*108})
        record = self.session.record_round('miss', Bets.from_numbers({5: 1}), result)
        self.assertEqual(record['payout'], 0)
        with self.assertRaisesRegex(ValueError, 'choice'):
            self.session.record_round('unresolved', Bets.full(), result)

    def test_zero_bet_and_insufficient_balance_do_not_add_rounds(self):
        with self.assertRaises(ValueError):
            self.session.record_round('zero', Bets(), LEAF)
        with self.assertRaisesRegex(ValueError, 'balance'):
            self.session.record_round('too-big', Bets.full(360), LEAF)
        self.assertEqual(read_session(self.session.path)['rounds'], [])
        self.assertEqual(self.session.balance, 10000)

    def test_retry_is_idempotent_and_conflicting_retry_is_rejected(self):
        one = self.paid('same')
        self.assertEqual(self.paid('same'), one)
        with self.assertRaisesRegex(ValueError, 'different'):
            self.session.record_round('same', Bets.full(), LEAF)
        self.assertEqual(self.session.balance, 9980)
        self.assertEqual(len(read_session(self.session.path)['rounds']), 1)

    def test_no_monetary_cap_but_bonus_cap_is_validated(self):
        result = ResolvedRound(WheelResult(1, 'StormBonus'), 20000)
        record = self.session.record_round('big', Bets.from_numbers({1: 9}, base_bet=1000), result)
        self.assertEqual(record['payout'], 180000000)
        for bonus, value in [('StormBonus', 20001), ('HotSpot', 10001)]:
            with self.assertRaises(ValueError):
                ResolvedRound(WheelResult(1, bonus), value)

    def test_large_balances_are_not_limited_by_sqlite_integer_width(self):
        result = ResolvedRound(WheelResult(1, 'StormBonus'), 20000)
        with Session(self.temp.name,achievement_stars=2**63-1) as session:
            session.record_round('large-bankroll',Bets.from_numbers({1:5000}),result)
            self.assertGreater(session.balance,2**63)
            self.assertEqual(read_session(session.path)['session']['balance'],session.balance)

    def test_each_spot_limit_uses_original_stake_not_chaser_fees(self):
        for index in range(22):
            limit=100000 if index<20 else 50000 if index==20 else 30000
            counts=[0]*22;counts[index]=limit//10
            allowed=Bets(10,counts[:20],counts[20],counts[21]);allowed.validate_limits()
            counts[index]+=1
            rejected=Bets(10,counts[:20],counts[20],counts[21])
            with self.assertRaisesRegex(ValueError,f'Spot bet limit: {index+1} {limit}'):
                rejected.validate_limits()
            before=self.session.balance
            with self.assertRaisesRegex(ValueError,'Spot bet limit'):
                self.session.record_round(f'over-{index}',rejected,LEAF)
            self.assertEqual(self.session.balance,before)
        maximum=Bets(10,(10000,)*20,5000,3000)
        maximum.validate_limits()
        self.assertEqual(maximum.cost,2369000)
        self.session.enable_degenerate();self.session.enable_ape()
        win=ResolvedRound(WheelResult(1,'StormBonus',2),20000)
        record=self.session.record_round('maximum-with-chasers',maximum,win)
        self.assertEqual(record['effective_stake'],180000)
        self.assertEqual(record['payout'],3600000000)

    def test_legacy_overlimit_archive_stays_read_only(self):
        from unittest.mock import patch
        import hashlib
        with Session(self.temp.name,achievement_stars=1000) as session:
            with patch.object(Bets,'validate_limits',return_value=None):
                session.record_round('legacy',Bets.from_numbers({1:10001},base_bet=10),LEAF)
            path=session.path
        before=hashlib.sha256(path.read_bytes()).hexdigest()
        archive=read_session(path)
        self.assertEqual(archive['rounds'][0]['total_bet'],100010)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),before)

    def test_consecutive_skip_limit_then_paid_round_resets_streak(self):
        for i in range(5):
            self.skip(str(i))
        self.assertFalse(self.session.can_skip())
        with self.assertRaisesRegex(ValueError, 'Skip'):
            self.skip('sixth')
        self.paid('reset')
        self.assertTrue(self.session.can_skip())

    def test_rolling_limit_includes_new_round_and_expires_oldest(self):
        for block, skipped in enumerate([True, False, True, False]):
            for i in range(5):
                (self.skip if skipped else self.paid)(f'{block}-{i}')
        # Current window already has ten skips, but its oldest skip expires now.
        self.assertTrue(self.session.can_skip())
        self.skip('expired')
        records = read_session(self.session.path)['rounds']
        self.assertEqual(sum(r['skipped'] for r in records[-20:]), 10)

    def test_ten_skips_in_short_window_block_another(self):
        for i in range(5):
            self.skip(f'a{i}')
        self.paid('reset')
        for i in range(5):
            self.skip(f'b{i}')
        self.paid('reset2')
        self.assertFalse(self.session.can_skip())

    def test_skip_retains_details_without_payout_or_payment_ratio(self):
        result = ResolvedRound(WheelResult(3, 'StormBonus'), details={'offers': [300, 30, 200]})
        record = self.session.record_round('skip', Bets.full(), result, skipped=True)
        self.assertEqual(record['balance_after'], 10000)
        self.assertIsNone(record['payout_total_bet_multiple'])
        self.assertEqual(record['payload']['result']['details']['offers'], [300, 30, 200])

    def test_invalid_details_never_mutate_balance(self):
        with self.assertRaises(ValueError):
            ResolvedRound(WheelResult(), details={'invalid': math.nan})
        self.assertEqual(self.session.balance, 10000)

    def test_concurrent_bridge_calls_are_serialized(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(self.paid, map(str, range(20))))
        archive = read_session(self.session.path)
        self.assertEqual(len(archive['rounds']), 20)
        self.assertEqual(archive['session']['balance'], 9600)

    def test_new_files_always_start_fresh_and_old_files_cannot_resume(self):
        self.paid('old')
        old_path = self.session.path
        self.session.close()
        with self.assertRaises(ValueError):
            self.paid('after-close')
        with Session(self.temp.name) as fresh:
            self.assertNotEqual(old_path, fresh.path)
            self.assertEqual(fresh.balance, 10000)
        self.assertEqual(read_session(old_path)['session']['balance'], 9980)
        self.assertEqual(len(list(Path(self.temp.name).glob('*.sqlite'))), 2)


if __name__ == '__main__':
    unittest.main()
