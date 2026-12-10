"""Local pywebview bridge and serialized interactive round controller."""
from dataclasses import asdict
from functools import wraps
from pathlib import Path
from random import Random
from threading import RLock

from .core import BASE_BETS, Bets, ResolvedRound, Session, canonical, integer, read_session
from .model import ApproximateModel

UI = Path(__file__).with_name('ui')


def transport(value):
    """Keep unbounded point amounts exact across the JavaScript number boundary."""
    if type(value) is int and abs(value) > 2**53-1:
        return str(value)
    if isinstance(value, dict):
        return {str(k): transport(v) for k,v in value.items()}
    if isinstance(value, (tuple, list)):
        return [transport(v) for v in value]
    return value


def bridge(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        with self._lock:
            try:
                return transport({'ok': True, **method(self, *args, **kwargs)})
            except (ValueError, TypeError, KeyError) as exc:
                return {'ok': False, 'error': str(exc)}
    return call


def parse_bets(payload):
    def count(value):
        if isinstance(value, str) and value.isascii() and value.isdigit():
            value = int(value)
        return integer(value, '下注份數')
    return Bets(integer(payload['base_bet'], 'base bet'),
                tuple(count(v) for v in payload['numbers']),
                count(payload['storm_chaser']), count(payload['x_chaser']))


class GameAPI:
    def __init__(self, directory='saves', *, model=None, seed=None):
        self._directory = Path(directory).resolve()
        self._directory.mkdir(parents=True, exist_ok=True)
        self._model = model or ApproximateModel(seed=seed)
        self._choices = Random(seed)
        self._lock = RLock()
        self._session = None
        self._pending = None
        self._last = None
        self._requests = {}

    def _state(self):
        pending = None
        if self._pending:
            p = self._pending
            pending = {'id': p['id'], 'wheel': asdict(p['wheel']), 'assignments': p['assignments'],
                       'choice_count': len(p['bonus'].options), 'total_bet': p['bets'].cost,
                       'effective_stake': p['bets'].effective_stake(p['wheel'])}
        return {'state': {'active': self._session is not None, 'pending': pending,
                          'balance': str(self._session.balance) if self._session else '10000',
                          'save_name': self._session.path.name if self._session else None,
                          'can_skip': bool(self._session and not pending and self._session.can_skip()),
                          'base_bets': BASE_BETS, 'last_round': self._last,
                          'model_version': self._model.version}}

    @bridge
    def get_state(self):
        return self._state()

    @bridge
    def new_game(self):
        if self._pending:
            raise ValueError('請先完成目前的 Bonus 選擇。')
        if self._session:
            self._session.close()
        self._session = Session(self._directory, model_version=self._model.version)
        self._last, self._requests = None, {}
        return self._state()

    @bridge
    def start_round(self, request_id, payload, skipped=False):
        if not self._session:
            raise ValueError('請先開始新遊戲。')
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 128 or type(skipped) is not bool:
            raise ValueError('無效的回合請求。')
        bets = parse_bets(payload)
        signature = canonical({'bets': asdict(bets), 'skipped': skipped})
        if request_id in self._requests:
            if self._requests[request_id]['signature'] != signature:
                raise ValueError('回合編號已使用。')
            return self._state()
        if self._pending:
            raise ValueError('請先完成目前的 Bonus 選擇。')
        if skipped:
            if not self._session.can_skip():
                raise ValueError('已達跳過上限：連續 5 回合或任意 20 回合內 10 次。')
        elif bets.cost <= 0 or bets.cost > self._session.balance:
            raise ValueError('請下注正數，且總下注不能超過餘額。')
        wheel, bonus, assignments = self._model.draw()
        self._requests[request_id] = {'signature': signature}
        self._pending = {'id': request_id, 'bets': bets, 'skipped': skipped, 'wheel': wheel,
                         'bonus': bonus, 'assignments': assignments,
                         'fallback_choice': self._choices.randrange(len(bonus.options)) if bonus else None}
        if not bonus or skipped or not bets.effective_stake(wheel) or len(bonus.options) == 1:
            self._finish(None if not bonus or len(bonus.options) > 1 else 0)
        return self._state()

    def _finish(self, choice, *, automatic=False):
        p = self._pending
        bonus = p['bonus']
        result = bonus.resolved(p['wheel'], choice) if bonus else ResolvedRound(p['wheel'])
        result.details['wheel_assignments'] = p['assignments']
        result.details['automatic_choice_on_close'] = automatic
        if not self._last:
            result.details['model_configuration'] = self._model.configuration()
        record = self._session.record_round(p['id'], p['bets'], result, skipped=p['skipped'])
        self._requests[p['id']]['choice'] = choice
        self._last, self._pending = record, None

    @bridge
    def choose(self, request_id, choice):
        if not self._pending:
            if request_id in self._requests and self._requests[request_id].get('choice') == choice:
                return self._state()
            raise ValueError('此回合已完成或不存在。')
        if self._pending['id'] != request_id:
            raise ValueError('選擇不屬於目前回合。')
        self._finish(choice)
        return self._state()

    def _close(self):
        with self._lock:
            if self._pending:
                self._finish(self._pending['fallback_choice'], automatic=True)
            if self._session:
                self._session.close()
                self._session = None


def run(directory='saves', *, seed=None):
    try:
        import webview
    except ImportError as exc:
        raise SystemExit('請先安裝桌面依賴：py -3.13 -m pip install -r requirements.txt') from exc
    api = GameAPI(directory, seed=seed)
    window = webview.create_window('Lightning Storm · 單機實驗室', str(UI/'index.html'), js_api=api,
                                   width=1440, height=960, min_size=(1050, 740), background_color='#0b1017')
    window.events.closed += api._close
    try:
        webview.start(gui='edgechromium', private_mode=True)
    finally:
        api._close()
