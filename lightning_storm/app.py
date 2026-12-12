"""Local pywebview bridge and serialized interactive round controller."""
from dataclasses import asdict
from functools import wraps
from pathlib import Path
from random import Random
import json
import sqlite3
import zlib
from threading import Event, RLock
from time import monotonic, sleep

from .core import BET_LIMITS, CHIP_VALUES, Bets, ResolvedRound, Session, canonical, integer, read_round, read_session
from .model import ApproximateModel
from .statistics import round_preview
from .history import History
from .bonuses import symbol_layout
from .achievements import Achievements

UI = Path(__file__).with_name('ui')
WINDOW_TITLES = {'zh-Hans':'Lightning Storm · 单机实验室', 'zh-Hant':'Lightning Storm · 單機實驗室',
                 'en':'Lightning Storm · Local Lab', 'es':'Lightning Storm · Laboratorio local'}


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
            except (ValueError, TypeError, KeyError, OSError, sqlite3.DatabaseError) as exc:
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
        self._preferences = self._directory/'preferences.json'
        self._language = 'en'
        try:
            language=json.loads(self._preferences.read_text(encoding='utf-8')).get('language')
            if language in ('zh-Hans','zh-Hant','en','es'):
                self._language=language
        except (OSError, ValueError, AttributeError):
            pass
        self._model = model or ApproximateModel(seed=seed)
        self._choices = Random(seed)
        self._features = tuple(self._model.symbols) if hasattr(self._model, 'symbols') else symbol_layout(rng=self._choices)
        self._numbers = tuple(range(1,21))
        self._lock = RLock()
        self._session = None
        self._pending = None
        self._last = None
        self._settled_low = None
        self._recent = []
        self._window = None
        self._requests = {}
        self._extreme_requests = {}
        self._extreme_progress = None
        self._extreme_control = None
        self._achievements = Achievements(self._directory)
        self._achievement_events = []
        self._picked_save = None
        self._history = None
        self._achievement_rounds = []

    def _state(self):
        stars=self._achievements.total_stars
        pending = None
        if self._pending:
            p = self._pending
            pending = {'id': p['id'], 'wheel': asdict(p['wheel']), 'assignments': p['assignments'],
                       'sector': p['sector'], 'phase':p['phase'], 'skipped':p['skipped'],
                       'choice_count': len(p['bonus'].options) if p['bonus'] else 0,
                       'total_bet':0 if p['skipped'] else p['bets'].cost,
                       'effective_stake':0 if p['skipped'] else p['bets'].effective_stake(p['wheel'])}
            if p['wheel'].bonus == 'StormBonus':
                pending['board'] = {key:p['bonus'].metadata[key] for key in ('regulars','globals')}
            if p['phase'] == 'bonus':
                resolved = p['bonus'].resolved(p['wheel'],p['choice']) if p['bonus'] else ResolvedRound(p['wheel'])
                pending['presentation'] = {'skipped':p['skipped'],'effective_stake':pending['effective_stake'],
                                           'payload':{'result':asdict(resolved),'bets':asdict(p['bets'])}}
        available_balance=self._session.balance-(pending['total_bet'] if pending else 0) if self._session else 10000+250*stars
        return {'state': {'active': self._session is not None, 'pending': pending,
                          'language':self._language,
                          'degenerate_mode': bool(self._session and self._session.degenerate_mode),
                          'ape_mode':bool(self._session and self._session.ape_mode),
                          'achievement_count':self._achievements.count,
                          'achievement_stars':stars,
                          'session_achievement_stars':self._session.achievement_stars if self._session else stars,
                          'starting_balance':str(self._session.starting_balance if self._session else 10000+250*stars),
                          'debt_limit':str(self._session.debt_limit if self._session else 30000+500*stars),
                          'balance_floor':None if self._session and self._session.ape_mode else str(self._session.balance_floor if self._session else 0),
                          'next_starting_balance':str(10000+250*stars),
                          'next_debt_limit':str(30000+500*stars),
                          'achievement_total':len(self._achievements.catalog),
                          'achievement_events':self._achievement_events,
                          'balance': str(available_balance),
                          'completed_rounds':self._last['sequence'] if self._last else 0,
                          'recent_rounds':self._recent,
                          'save_name': self._session.path.name if self._session else None,
                          'save_temporary':bool(self._session and self._session.temporary),
                          'can_skip': bool(self._session and not pending and self._session.can_skip()),
                          'base_bets': CHIP_VALUES if self._session and (self._session.ape_mode or available_balance>=100000) else CHIP_VALUES[:-1],
                          'bet_limits':BET_LIMITS, 'last_round': self._last,
                          'wheel_features': self._features,
                          'wheel_numbers': self._numbers,
                          'model_rtp':getattr(self._model,'rtp_calibration',{}).get('analytic'),
                          'model_version': self._model.version}}

    @bridge
    def get_state(self):
        return self._state()

    @bridge
    def set_language(self, language):
        if language not in ('zh-Hans','zh-Hant','en','es'):
            raise ValueError('Unsupported language')
        temporary=self._preferences.with_suffix('.json.tmp')
        temporary.write_text(json.dumps({'language':language})+'\n',encoding='utf-8')
        temporary.replace(self._preferences)
        self._language=language
        if self._window:
            self._window.set_title(WINDOW_TITLES[language])
        return self._state()

    @bridge
    def new_game(self):
        if self._pending:
            raise ValueError('請先完成目前回合與 Bonus 過程。')
        if self._session:
            self._achievement_events.extend(self._achievements.reconcile(self._session.path))
        stars=self._achievements.total_stars
        if self._session:
            self._session.close()
        self._session = Session(self._directory, model_version=self._model.version,temporary=True,
                                achievement_stars=stars)
        self._picked_save = None
        self._history = None
        self._last, self._requests = None, {}
        self._extreme_requests = {}
        self._extreme_progress = None
        self._extreme_control = None
        self._settled_low = self._session.balance
        self._recent = []
        self._achievement_rounds = []
        return self._state()

    @bridge
    def enable_degenerate(self):
        if not self._session or self._pending:
            raise ValueError('Please finish the current round before enabling this mode')
        if self._session.ape_mode:raise ValueError('Ape Mode is already active')
        self._session.enable_degenerate()
        archive=read_session(self._session.path)
        self._achievement_events.extend(self._achievements.unlock({'degenerate'},archive['session']['degenerate_activated_at'],self._session.path.name))
        return self._state()

    @bridge
    def enable_ape(self):
        if not self._session or self._pending:
            raise ValueError('Please finish the current round before enabling this mode')
        self._session.enable_ape()
        return self._state()

    @bridge
    def extreme_auto_spin(self, request_id, payload, rounds):
        if not self._session or not self._session.ape_mode:
            raise ValueError('XXXTreme Auto Spin requires Ape Mode')
        if not isinstance(request_id,str) or not 1<=len(request_id)<=96:
            raise ValueError('Invalid batch request')
        integer(rounds,'batch rounds',100,1000000)
        if rounds not in (100,250,500,1000,2000,100000,1000000):raise ValueError('Invalid batch rounds')
        bets=parse_bets(payload)
        signature=canonical({'bets':asdict(bets),'rounds':rounds})
        previous=self._extreme_requests.get(request_id)
        if previous:
            if previous['signature']!=signature:raise ValueError('Batch ID already used')
            return {**self._state(),'summary':previous['summary']}
        if self._pending:raise ValueError('Please finish the current round before starting a batch')
        bets.validate_limits()
        if bets.cost>10000:raise ValueError('XXXTreme wagers cannot exceed 10000 PTS')
        self._session.validate_bet(bets.cost)
        summary={'requested':rounds,'completed':0,'balance_before':self._session.balance,
                 'total_bet':0,'payout':0,'outcomes':{name:0 for name in ('Leaf','BatteryCharger','MonsterMash','Fireball','HotSpot','StormBonus')},
                 'top_results':{name:[] for name in ('BatteryCharger','MonsterMash','Fireball','HotSpot','StormBonus')},
                 'stopped_reason':None,'cancelled':False,'first_sequence':None,'last_sequence':None}
        started=monotonic() if rounds<=2000 else None
        control=(request_id,Event()) if rounds>2000 else None
        self._extreme_control=control
        self._extreme_progress={'id':request_id,'completed':0,'requested':rounds}
        try:
            for index in range(rounds):
                if control and control[1].is_set():
                    summary['cancelled']=True
                    break
                try:
                    self._start_round(f'extreme:{request_id}:{index}',payload)
                    p=self._pending
                    p['choice']=p['fallback_choice']
                    p['choice_method']='random' if p['bonus'] and len(p['bonus'].options)>1 else 'automatic'
                    p['phase']='bonus'
                    self._finish(p['choice'])
                except (ValueError,OSError,sqlite3.DatabaseError) as exc:
                    summary['stopped_reason']=str(exc)
                    break
                record=self._last
                # Batch retries use the batch summary; individual records remain in SQLite.
                self._requests.pop(p['id'],None)
                summary['completed']+=1
                summary['total_bet']+=record['total_bet']
                summary['payout']+=record['payout']
                summary['outcomes'][record['payload']['result']['wheel']['bonus'] or 'Leaf']+=1
                result=record['payload']['result'];wheel=result['wheel']
                if wheel['bonus']:
                    top=summary['top_results'][wheel['bonus']]
                    top.append({'sequence':record['sequence'],'number':wheel['number'],
                                'multiplier':result['multiplier'],'boost':wheel['boost'],
                                'participated':record['effective_stake']>0,
                                'mean':result['details']['final_summary']['mean'] if wheel['bonus'] in ('HotSpot','StormBonus') else None})
                    top.sort(key=lambda row:(-row['multiplier'],-row['boost'],-row['sequence']))
                    del top[5:]
                if summary['first_sequence'] is None:summary['first_sequence']=record['sequence']
                summary['last_sequence']=record['sequence']
                if started is not None:
                    remaining=started+summary['completed']/50-monotonic()
                    if remaining>0:sleep(remaining)
                self._extreme_progress={'id':request_id,'completed':summary['completed'],'requested':rounds}
        finally:
            self._extreme_control=None
        summary['balance_after']=self._session.balance
        summary['net']=summary['payout']-summary['total_bet']
        self._extreme_requests[request_id]={'signature':signature,'summary':summary}
        return {**self._state(),'summary':summary}

    def stop_extreme(self, request_id):
        # Do not acquire the game lock: the running batch holds it until it finishes.
        if not isinstance(request_id,str) or not 1<=len(request_id)<=96:
            return {'ok':False,'error':'Invalid batch request'}
        control=self._extreme_control
        if not control or control[0]!=request_id:
            return {'ok':True,'accepted':False}
        control[1].set()
        return {'ok':True,'accepted':True}

    def get_extreme_progress(self, request_id):
        # The batch holds the game lock; publish whole snapshots so polling never waits for it.
        if not isinstance(request_id,str) or not 1<=len(request_id)<=96:
            return {'ok':False,'error':'Invalid batch request'}
        progress=self._extreme_progress
        return {'ok':True,'progress':dict(progress) if progress and progress['id']==request_id else None}

    @bridge
    def get_achievements(self):
        return {'achievements':self._achievements.public()}

    @bridge
    def start_round(self, request_id, payload, skipped=False):
        self._start_round(request_id,payload,skipped)
        return self._state()

    def _start_round(self, request_id, payload, skipped=False):
        if not self._session:
            raise ValueError('請先開始新遊戲。')
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 128 or type(skipped) is not bool:
            raise ValueError('無效的回合請求。')
        bets = parse_bets(payload)
        signature = canonical({'bets': asdict(bets), 'skipped': skipped})
        if request_id in self._requests:
            if self._requests[request_id]['signature'] != signature:
                raise ValueError('回合編號已使用。')
            return
        if self._pending:
            raise ValueError('請先完成目前回合與 Bonus 過程。')
        if skipped:
            if not self._session.can_skip():
                raise ValueError('已達跳過上限：連續 5 回合或任意 20 回合內 10 次。')
        else:
            bets.validate_limits()
            self._session.validate_bet(bets.cost)
        wheel, bonus, assignments = self._model.draw()
        self._features = tuple(getattr(self._model,'symbols',self._features))
        self._numbers = tuple(getattr(self._model,'number_order',range(1,21)))
        self._requests[request_id] = {'signature': signature}
        self._pending = {'id': request_id, 'bets': bets, 'skipped': skipped, 'wheel': wheel,
                         'bonus': bonus, 'assignments': assignments, 'phase':'wheel', 'choice':None,
                         'sector': 2*self._numbers.index(wheel.number) if wheel.number else self._choices.randrange(19)*2+1,
                         'number_order':self._numbers,
                         'fallback_choice': self._choices.randrange(len(bonus.options)) if bonus else None,
                         'choice_method':'automatic'}
        return

    @bridge
    def reveal_wheel(self, request_id):
        if not self._pending or self._pending['id'] != request_id:
            raise ValueError('此回合已完成或不存在。')
        p=self._pending
        if p['phase'] == 'wheel':
            participates=not p['skipped'] and p['bets'].effective_stake(p['wheel'])
            p['phase']='choice' if p['bonus'] and len(p['bonus'].options)>1 and participates else 'bonus'
            p['choice']=0 if p['bonus'] and len(p['bonus'].options)==1 else None
        return self._state()

    def _finish(self, choice, *, automatic=False):
        p = self._pending
        bonus = p['bonus']
        result = bonus.resolved(p['wheel'], choice) if bonus else ResolvedRound(p['wheel'])
        if bonus and result.multiplier is None:
            result.details['observation_choice'] = p['fallback_choice']
            result.details['observation_multiplier'] = bonus.options[p['fallback_choice']]
        result.details['wheel_assignments'] = p['assignments']
        result.details['wheel_sector'] = p['sector']
        result.details['wheel_number_order'] = p['number_order']
        covered = {'storm':[i+1 for i,(name,_) in enumerate(p['assignments']) if name == 'StormBonus' and p['bets'].storm_chaser and not p['skipped']],
                   'x':[i+1 for i,(_,boost) in enumerate(p['assignments']) if boost > 1 and p['bets'].x_chaser and not p['skipped']]}
        result.details['chaser_coverage'] = covered
        result.details['temporary_number_stakes'] = [
            0 if p['skipped'] else p['bets'].base_bet*(units+(p['bets'].storm_chaser if i+1 in covered['storm'] else 0)
                                +(p['bets'].x_chaser if i+1 in covered['x'] else 0))
            for i,units in enumerate(p['bets'].numbers)]
        result.details['automatic_choice_on_close'] = automatic
        result.details['choice_method'] = p['choice_method']
        result.details['degenerate_mode'] = self._session.degenerate_mode
        result.details['balance_floor'] = self._session.balance_floor
        result.details['ape_mode'] = self._session.ape_mode
        # Streak history keeps ten rounds; this settled minimum covers the whole save.
        result.details['settled_low_before'] = self._settled_low
        if not self._last:
            result.details['model_configuration'] = self._model.configuration()
        record = self._session.record_round(p['id'], p['bets'], result, skipped=p['skipped'])
        self._requests[p['id']]['choice'] = choice
        self._requests[p['id']]['choice_method'] = p['choice_method']
        stake = record['effective_stake']
        display_multiplier = record['payout']//stake if stake else result.multiplier or result.details.get('observation_multiplier',0)
        self._recent.append(round_preview(record) | {'payout_base_units':record['payout_base_units'],
                            'base_bet':p['bets'].base_bet, 'effective_stake':stake,
                            'participated':bool(stake and not p['skipped']), 'display_multiplier':display_multiplier,
                            'final_summary':result.details.get('final_summary')})
        self._recent = self._recent[-10:]
        self._last, self._pending = record, None
        self._settled_low=min(self._settled_low,record['balance_after'])
        self._achievement_rounds=(self._achievement_rounds+[record])[-10:]
        if not self._session.ape_mode:
            self._achievement_events.extend(self._achievements.record(self._achievement_rounds,self._session.degenerate_mode,self._session.path.name))

    @bridge
    def choose(self, request_id, choice, method='manual'):
        if method not in ('manual','random'):
            raise ValueError('Invalid choice method')
        if not self._pending:
            if request_id in self._requests and self._requests[request_id].get('choice') == choice and self._requests[request_id].get('choice_method') == method:
                return self._state()
            raise ValueError('此回合已完成或不存在。')
        if self._pending['id'] != request_id:
            raise ValueError('選擇不屬於目前回合。')
        p=self._pending
        if p['phase']=='bonus' and p['choice']==choice and p['choice_method']==method:
            return self._state()
        if p['phase']!='choice':
            raise ValueError('目前尚未開放選擇。')
        integer(choice,'Bonus 選擇',0,len(p['bonus'].options)-1)
        p['choice'],p['phase']=choice,'bonus'
        p['choice_method']=method
        return self._state()

    @bridge
    def complete_round(self, request_id):
        if not self._pending:
            if request_id in self._requests and 'choice' in self._requests[request_id]:
                return self._state()
            raise ValueError('此回合不存在。')
        if self._pending['id']!=request_id or self._pending['phase']!='bonus':
            raise ValueError('請先完成輪盤與 Bonus 選擇。')
        self._finish(self._pending['choice'])
        return self._state()

    @bridge
    def pick_save(self):
        selected = self._window.create_file_dialog(directory=str(self._directory),
                                                   file_types=('SQLite (*.sqlite)',))
        if not selected:
            return {'selected':False}
        path = Path(selected[0]).resolve()
        if not path.is_file() or path.suffix.lower() != '.sqlite':
            raise ValueError('Invalid save file')
        self._picked_save = path
        return {'selected':True}

    def _archive_path(self, name):
        if name == 'picked' and self._picked_save:
            return self._picked_save
        if name == 'current' and self._session:
            return self._session.path
        if not isinstance(name, str) or Path(name).name != name or not name.endswith('.sqlite'):
            raise ValueError('無效的存檔名稱。')
        path = (self._directory/name).resolve()
        if path.parent != self._directory or not path.is_file():
            raise ValueError('找不到這個存檔。')
        return path

    @bridge
    def list_saves(self):
        saves = []
        for path in sorted(self._directory.glob('*.sqlite'),reverse=True):
            try:
                archive = read_session(self._archive_path(path.name),metadata_only=True)
                if archive['session']['temporary'] and (not self._session or path!=self._session.path):continue
                saves.append({'name':path.name, 'created_at':archive['session']['created_at'],
                              'balance':str(archive['session']['balance']), 'rounds':archive['count'],
                              'current':bool(self._session and path == self._session.path)})
            except (ValueError, OSError, sqlite3.DatabaseError, TypeError, KeyError):
                saves.append({'name':path.name, 'error':'存檔無法讀取或版本不支援'})
        return {'saves':saves}

    @bridge
    def get_history(self, name='current', page=0, kind='all', bonus='all'):
        integer(page,'頁碼',0)
        if kind not in ('all','paid','skipped') or bonus not in ('all','Leaf','BatteryCharger','MonsterMash','Fireball','HotSpot','StormBonus'):
            raise ValueError('無效的篩選條件。')
        path = self._archive_path(name)
        stat = path.stat()
        key = (path,stat.st_size,stat.st_mtime_ns,self._last['sequence'] if self._session and self._session.path==path and self._last else 0)
        if self._history is None or self._history_key!=key:
            self._history = History(path)
            self._history_key = key
        return self._history.page(page,kind,bonus)

    @bridge
    def compress_copy(self):
        from .compress import compress_save
        if not self._picked_save or not self._history or self._picked_save!=self._history.path:
            raise ValueError('Open a save first')
        return {'path':str(compress_save(self._picked_save))}

    @bridge
    def chart_chunk(self,index):
        if not self._history:
            raise ValueError('Open a save first')
        integer(index,'chart chunk',0,len(self._history.chunks)-1)
        return {'rows':zlib.decompress(self._history.chunks[index]).decode()}

    @bridge
    def get_round(self, name, sequence):
        integer(sequence,'回合編號',1)
        record = read_round(self._archive_path(name),sequence)
        if not record:
            raise ValueError('找不到這個回合。')
        return {'record':record}

    def _close(self):
        with self._lock:
            preserve=False
            try:
                if self._pending:
                    p=self._pending
                    choice=p['choice'] if p['choice'] is not None else p['fallback_choice']
                    self._finish(choice, automatic=True)
                if self._session:
                    self._achievement_events.extend(self._achievements.reconcile(self._session.path))
            except (OSError,ValueError,sqlite3.DatabaseError):
                preserve=True
            finally:
                if self._session:
                    self._session.close(discard_temporary=not preserve)
                    self._session = None
                self._pending = None


def run(directory='saves', *, seed=None):
    try:
        import webview
    except ImportError as exc:
        raise SystemExit('請先安裝桌面依賴：py -3.13 -m pip install -r requirements.txt') from exc
    api = GameAPI(directory, seed=seed)
    window = webview.create_window(WINDOW_TITLES[api._language], str(UI/'index.html'), js_api=api,
                                   width=1440, height=960, min_size=(1050, 740), background_color='#0b1017')
    api._window = window
    window.events.closed += api._close
    try:
        webview.start(gui='edgechromium', private_mode=True)
    finally:
        api._close()
