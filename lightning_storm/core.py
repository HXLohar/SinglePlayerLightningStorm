from __future__ import annotations

from dataclasses import asdict, dataclass, field
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import zlib
from threading import RLock
from uuid import uuid4

CHIP_VALUES = (10, 50, 250, 1000, 10000)
# Keep older ledger units readable; the UI offers CHIP_VALUES only.
BASE_BETS = (10, 20, 40, 50, 60, 80, 100, 120, 160, 200, 240, 250, 280, 320, 360, 400, 500, 600, 800, 1000, 10000)
BET_LIMITS = (100000,)*20+(50000,30000)
SYMBOL_COUNTS = {'Leaf': 19, 'BatteryCharger': 6, 'MonsterMash': 5,
                 'Fireball': 4, 'HotSpot': 4, 'StormBonus': 1}
BONUS_CAPS = {'BatteryCharger': 10000, 'MonsterMash': 10000, 'Fireball': 10000,
              'HotSpot': 10000, 'StormBonus': 20000}


def integer(value, name, minimum=0, maximum=None):
    if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f'Invalid {name}: {value!r}')
    return value


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


@dataclass(frozen=True)
class Bets:
    base_bet: int = 20
    numbers: tuple[int, ...] = (0,)*20
    storm_chaser: int = 0
    x_chaser: int = 0

    def __post_init__(self):
        if type(self.base_bet) is not int or self.base_bet not in BASE_BETS:
            raise ValueError('Unsupported base bet')
        object.__setattr__(self, 'numbers', tuple(self.numbers))
        if len(self.numbers) != 20:
            raise ValueError('Exactly 20 numbered bet counts are required; Leaf is not a bet spot')
        for count in (*self.numbers, self.storm_chaser, self.x_chaser):
            integer(count, 'bet count')

    @classmethod
    def from_numbers(cls, numbers, base_bet=20, storm_chaser=0, x_chaser=0):
        counts = [0]*20
        for number, count in numbers.items():
            integer(number, 'number', 1, 20)
            counts[number-1] = count
        return cls(base_bet, tuple(counts), storm_chaser, x_chaser)

    @classmethod
    def full(cls, base_bet=20):
        return cls(base_bet, (1,)*20, 1, 1)

    @property
    def cost(self):
        # All supported denominations are multiples of 10, so these costs are exact integer points.
        return self.base_bet * (10*sum(self.numbers)+27*self.storm_chaser+78*self.x_chaser)//10

    def effective_stake(self, wheel):
        if wheel.number is None:
            return 0
        units = self.numbers[wheel.number-1]
        if wheel.bonus == 'StormBonus':
            units += self.storm_chaser
        if wheel.boost > 1:
            units += self.x_chaser
        return units*self.base_bet

    def validate_limits(self):
        for index,(count,limit) in enumerate(zip((*self.numbers,self.storm_chaser,self.x_chaser),BET_LIMITS),1):
            if count*self.base_bet>limit:raise ValueError(f'Spot bet limit: {index} {limit} PTS')


@dataclass(frozen=True)
class WheelResult:
    number: int | None = None
    bonus: str | None = None
    boost: int = 1

    def __post_init__(self):
        integer(self.boost, 'wheel boost', 1, 50)
        if self.number is None:
            if self.bonus is not None or self.boost != 1:
                raise ValueError('Leaf cannot trigger a bonus or a boost')
        else:
            integer(self.number, 'winning number', 1, 20)
            if self.bonus not in BONUS_CAPS:
                raise ValueError('Numbered sectors require a known bonus')


@dataclass(frozen=True)
class ResolvedRound:
    wheel: WheelResult
    multiplier: int | None = None
    details: dict = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.wheel, WheelResult):
            raise ValueError('Invalid wheel result')
        if self.wheel.number is None:
            if self.multiplier is not None:
                raise ValueError('Leaf has no player bonus multiplier')
        elif self.multiplier is not None:
            integer(self.multiplier, 'final bonus multiplier', 1, BONUS_CAPS[self.wheel.bonus])
        if not isinstance(self.details, dict):
            raise ValueError('Round details must be an object')
        canonical(self.details)


SCHEMA = '''
CREATE TABLE session (
    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, closed_at TEXT,
    starting_balance TEXT NOT NULL, balance TEXT NOT NULL,
    model_version TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','closed')),
    balance_floor TEXT NOT NULL DEFAULT '0', degenerate_activated_at TEXT,
    temporary INTEGER NOT NULL DEFAULT 0,
    achievement_stars INTEGER NOT NULL DEFAULT 0, debt_limit TEXT NOT NULL DEFAULT '30000',
    ape_activated_at TEXT
);
CREATE TABLE rounds (
    sequence INTEGER PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
    settled_at TEXT NOT NULL, skipped INTEGER NOT NULL CHECK(skipped IN (0,1)),
    total_bet TEXT NOT NULL, effective_stake TEXT NOT NULL, payout TEXT NOT NULL,
    balance_before TEXT NOT NULL, balance_after TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE blocks(first INTEGER PRIMARY KEY, data BLOB NOT NULL);
PRAGMA user_version=2;
'''


BLOCK_SIZE = 100


def compact_payload(payload):
    result = json.loads(payload)['result']
    wheel = result['wheel']
    options = result['details'].get('options') if wheel['bonus'] in ('HotSpot','StormBonus') else None
    stats = [min(options), max(options), sum(options), len(options)] if options else None
    return canonical([wheel['number'], wheel['bonus'], wheel['boost'], result['multiplier'], stats])


def pack_block(db, last):
    first = last - BLOCK_SIZE + 1
    rows = db.execute('SELECT sequence,payload FROM rounds WHERE sequence BETWEEN ? AND ? ORDER BY sequence',
                      (first,last)).fetchall()
    if len(rows) != BLOCK_SIZE:
        raise ValueError('Incomplete block')
    data = zlib.compress(canonical([row[1] for row in rows]).encode(), 6)
    db.execute('INSERT INTO blocks VALUES (?,?)', (first,data))
    db.executemany('UPDATE rounds SET payload=? WHERE sequence=?',
                   ((compact_payload(payload),seq) for seq,payload in rows))


def full_rows(db, rows):
    cached = None
    for row in rows:
        if row['payload'].startswith('['):
            first = (row['sequence']-1)//BLOCK_SIZE*BLOCK_SIZE+1
            if first != cached:
                block = db.execute('SELECT data FROM blocks WHERE first=?',(first,)).fetchone()
                if not block:
                    raise ValueError('Missing round block')
                try:
                    payloads = json.loads(zlib.decompress(block[0]))
                except zlib.error as exc:
                    raise ValueError('Damaged round block') from exc
                if len(payloads)!=BLOCK_SIZE:
                    raise ValueError('Incomplete round block')
                cached = first
            row = dict(row, payload=payloads[row['sequence']-first])
        yield row


def read_round(path, sequence):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute('SELECT * FROM rounds WHERE sequence=?',(sequence,))
        return next((record_dict(row) for row in full_rows(db,rows)),None)


def record_dict(row):
    record = dict(row)
    for name in ('total_bet', 'effective_stake', 'payout', 'balance_before', 'balance_after'):
        record[name] = int(record[name])
    record['skipped'] = bool(record['skipped'])
    record['payload'] = json.loads(record['payload'])
    base = record['payload']['bets']['base_bet']
    record['payout_base_units'] = record['payout']//base
    record['payout_total_bet_multiple'] = record['payout']/record['total_bet'] if record['total_bet'] else None
    record['net'] = record['payout']-record['total_bet']
    return record


class Session:
    """Always creates a new session. Existing files are exposed only through read_session.

    All state and SQLite operations share a lock because pywebview bridge calls can
    arrive on different threads. Final amounts, including losing bets, commit together.
    """

    def __init__(self, directory='saves', *, model_version='rules-only-pending-review', temporary=False, achievement_stars=0):
        if not isinstance(model_version, str) or not model_version.strip():
            raise ValueError('A model version is required')
        self.achievement_stars = integer(achievement_stars, 'achievement stars', 0, 2**63-1)
        self.starting_balance = 10000+250*self.achievement_stars
        self.debt_limit = 30000+500*self.achievement_stars
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        now = datetime.now().astimezone()
        session_id = uuid4().hex
        self.path = directory/f'{now:%Y-%m-%d_%H-%M-%S_%f}_{session_id[:8]}.sqlite'
        self.path.touch(exist_ok=False)
        self._lock = RLock()
        self._closed = False
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute('PRAGMA synchronous=FULL')
        with self._db:
            self._db.executescript(SCHEMA)
            self._db.execute('INSERT INTO session (id,created_at,closed_at,starting_balance,balance,model_version,status,temporary,achievement_stars,debt_limit) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?)',
                             (session_id, now.isoformat(), str(self.starting_balance), str(self.starting_balance), model_version, 'active',
                              int(temporary),self.achievement_stars,str(self.debt_limit)))

    @property
    def temporary(self):
        with self._lock:
            self._require_open()
            return bool(self._db.execute('SELECT temporary FROM session').fetchone()[0])

    @property
    def balance_floor(self):
        with self._lock:
            self._require_open()
            row=self._db.execute('SELECT balance_floor,ape_activated_at FROM session').fetchone()
            return None if row['ape_activated_at'] else int(row['balance_floor'])

    @property
    def degenerate_mode(self):
        with self._lock:
            self._require_open()
            return int(self._db.execute('SELECT balance_floor FROM session').fetchone()[0])<0

    @property
    def ape_mode(self):
        with self._lock:
            self._require_open()
            return bool(self._db.execute('SELECT ape_activated_at FROM session').fetchone()[0])

    def enable_degenerate(self):
        with self._lock:
            self._require_open()
            with self._db:
                self._db.execute("UPDATE session SET balance_floor='-' || debt_limit,degenerate_activated_at=COALESCE(degenerate_activated_at,?)",
                                 (datetime.now().astimezone().isoformat(),))

    def enable_ape(self):
        with self._lock:
            self._require_open()
            if not self.degenerate_mode:raise ValueError('Ape Mode requires degenerate mode')
            with self._db:
                self._db.execute('UPDATE session SET ape_activated_at=COALESCE(ape_activated_at,?)',
                                 (datetime.now().astimezone().isoformat(),))

    def validate_bet(self, cost):
        with self._lock:
            self._require_open()
            integer(cost,'bet cost',1)
            remaining=self.balance-cost
            if self.degenerate_mode and not self.ape_mode and remaining<0 and cost>5000:
                raise ValueError('Debt wagers cannot exceed 5000 PTS')
            floor=self.balance_floor
            if floor is not None and remaining<floor:raise ValueError('Insufficient balance')

    @property
    def balance(self):
        with self._lock:
            self._require_open()
            return int(self._db.execute('SELECT balance FROM session').fetchone()[0])

    def _require_open(self):
        if self._closed:
            raise ValueError('Session is closed; old saves are review-only')

    def can_skip(self):
        with self._lock:
            self._require_open()
            recent = [r[0] for r in self._db.execute('SELECT skipped FROM rounds ORDER BY sequence DESC LIMIT 19')]
            consecutive = 0
            for skipped in recent:
                if not skipped:
                    break
                consecutive += 1
            return consecutive < 5 and sum(recent)+1 <= 10

    def record_round(self, request_id, bets, resolved, *, skipped=False):
        if not isinstance(request_id, str) or not request_id or len(request_id) > 128:
            raise ValueError('A nonempty request ID of at most 128 characters is required')
        if not isinstance(bets, Bets) or not isinstance(resolved, ResolvedRound) or type(skipped) is not bool:
            raise ValueError('Invalid round input')
        payload = canonical({'bets': asdict(bets), 'result': asdict(resolved), 'skipped': skipped})
        with self._lock:
            self._require_open()
            previous = self._db.execute('SELECT * FROM rounds WHERE request_id=?', (request_id,)).fetchone()
            if previous:
                previous = next(full_rows(self._db,[previous]))
                if previous['payload'] != payload:
                    raise ValueError('Request ID already used with different round data')
                return record_dict(previous)
            if skipped:
                if not self.can_skip():
                    raise ValueError('Skip limit reached')
                cost, effective, payout = 0, 0, 0
            else:
                bets.validate_limits()
                cost = bets.cost
                if cost <= 0:
                    raise ValueError('A paid round requires a positive bet')
                effective = bets.effective_stake(resolved.wheel)
                if effective and resolved.multiplier is None:
                    raise ValueError('A participating player requires a resolved bonus choice')
                payout = effective*(resolved.multiplier or 0)
            before = self.balance
            if not skipped:self.validate_bet(cost)
            after = before-cost+payout
            # No monetary cap: only the final bonus multiplier has a game-specific cap.
            with self._db:
                cursor = self._db.execute('INSERT INTO rounds (request_id,settled_at,skipped,total_bet,effective_stake,payout,balance_before,balance_after,payload) VALUES (?,?,?,?,?,?,?,?,?)',
                                 (request_id, datetime.now().astimezone().isoformat(), int(skipped), str(cost), str(effective), str(payout), str(before), str(after), payload))
                if cursor.lastrowid % BLOCK_SIZE == 0:
                    pack_block(self._db,cursor.lastrowid)
                self._db.execute('UPDATE session SET balance=?', (str(after),))
                self._db.execute('UPDATE session SET temporary=0 WHERE temporary=1 AND (? OR EXISTS(SELECT 1 FROM rounds LIMIT 1 OFFSET 9))',(after>=2*self.starting_balance,))
            row = self._db.execute('SELECT * FROM rounds WHERE sequence=?',(cursor.lastrowid,)).fetchone()
            return record_dict(dict(row,payload=payload))

    def close(self, *, discard_temporary=True):
        with self._lock:
            if not self._closed:
                discard=discard_temporary and self.temporary
                with self._db:
                    self._db.execute("UPDATE session SET status='closed',closed_at=?", (datetime.now().astimezone().isoformat(),))
                self._db.close()
                self._closed = True
                if discard:
                    try:self.path.unlink()
                    except OSError:pass  # A concurrent reader may hold it; closed temporaries are cleaned on next startup.

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def read_session(path, *, metadata_only=False, achievements_only=False):
    """Read-only archive access, including a file left active by an interrupted process."""
    uri = Path(path).resolve().as_uri()+'?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        if db.execute('PRAGMA user_version').fetchone()[0] not in (1,2):
            raise ValueError('Unsupported save version')
        session = dict(db.execute('SELECT * FROM session').fetchone())
        session['balance_floor'] = int(session.get('balance_floor', 0))
        session['temporary'] = bool(session.get('temporary',False))
        session['achievement_stars'] = int(session.get('achievement_stars',0))
        session['debt_limit'] = int(session.get('debt_limit',30000))
        session['ape_activated_at'] = session.get('ape_activated_at')
        session['ape_mode'] = bool(session['ape_activated_at'])
        if session['ape_mode']:session['balance_floor']=None
        for name in ('starting_balance', 'balance'):
            session[name] = int(session[name])
        if metadata_only:
            return {'session': session, 'version':db.execute('PRAGMA user_version').fetchone()[0], 'count': db.execute('SELECT COUNT(*) FROM rounds').fetchone()[0]}
        records = []
        truncated = False
        for row in full_rows(db,db.execute('SELECT * FROM rounds ORDER BY sequence')):
            record = record_dict(row)
            # Ape mode lasts until the end of the save and cannot unlock achievements.
            if achievements_only and session['ape_mode'] and record['payload']['result']['details'].get('ape_mode'):
                truncated = True
                break
            records.append(record)
        balance = session['starting_balance']
        for record in records:
            if record['balance_before'] != balance:
                raise ValueError('Save ledger has an inconsistent opening balance')
            balance = balance-record['total_bet']+record['payout']
            if record['balance_after'] != balance:
                raise ValueError('Save ledger has an inconsistent closing balance')
        if not truncated and balance != session['balance']:
            raise ValueError('Save balance does not match its round ledger')
        return {'session': session, 'rounds': records}
