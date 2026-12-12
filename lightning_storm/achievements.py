"""Cross-save achievement catalog and atomic, shared CSV progress."""
from contextlib import contextmanager
import csv
from datetime import datetime
import os
from pathlib import Path
import sqlite3
import tempfile

from .core import BONUS_CAPS, read_session

PROGRESS = ('unlocked_at', 'save_name', 'round_sequence')


def participated(record):
    return not record['skipped'] and record['effective_stake'] > 0


def multiplier(record):
    return record['payload']['result']['multiplier'] or 0


def eligible(rule, target, history, mode):
    record=history[-1]
    result=record['payload']['result'];wheel=result['wheel'];details=result['details']
    if details.get('ape_mode'):return False
    paid=not record['skipped'];playing=participated(record);value=multiplier(record)
    def consecutive(count, predicate):
        return len(history)>=count and all(predicate(r) for r in history[-count:])
    if rule=='bad_decision':
        if not record['skipped']:return False
        if wheel['bonus'] in ('HotSpot','StormBonus'):
            choice=details.get('observation_choice');options=details.get('options',[])
            value=options[choice] if type(choice) is int and 0<=choice<len(options) else 0
        return value>=int(target)
    if rule=='prophet':
        return consecutive(5,lambda r:r['skipped'] and r['payload']['result']['wheel']['number'] is None)
    if not paid:
        return False
    if rule=='comeback':
        return not mode and record['balance_after']>=50000 and details.get('settled_low_before',record['balance_before'])<=500
    if rule=='near_miss':
        sector=details.get('wheel_sector');order=details.get('wheel_number_order',[]);assignments=details.get('wheel_assignments',[])
        if wheel['number'] is not None or type(sector) is not int or not 1<=sector<=37 or sector%2!=1 or len(order)!=20 or len(assignments)!=20:
            return False
        neighbors=order[sector//2:sector//2+2]
        return all(assignments[n-1][0] in BONUS_CAPS and assignments[n-1][1]>1 for n in neighbors)
    if rule=='debt':
        floor=details.get('balance_floor',-30000)
        return mode and floor<0 and record['balance_after']==floor
    if rule=='bankroll':return not mode and record['balance_after']>=int(target)
    if rule=='leaf_streak':return consecutive(int(target),lambda r:not r['skipped'] and r['payload']['result']['wheel']['number'] is None)
    if rule=='same_number':
        return wheel['number'] is not None and consecutive(3,lambda r:not r['skipped'] and r['payload']['result']['wheel']['number']==wheel['number'])
    if not playing:
        return False
    if rule=='multiplier':return value>=int(target)
    if rule=='maximum':return wheel['bonus']==target and value==BONUS_CAPS[target]
    if rule=='boost50':return wheel['boost']==50
    if rule=='chain_storm':return consecutive(2,lambda r:participated(r) and r['payload']['result']['wheel']['bonus']=='StormBonus')
    if rule=='double500':return consecutive(2,lambda r:participated(r) and multiplier(r)>=500)
    if rule=='both_chasers':
        bets=record['payload']['bets']
        return wheel['bonus']=='StormBonus' and wheel['boost']>1 and bets['storm_chaser']>0 and bets['x_chaser']>0
    if wheel['bonus']=='BatteryCharger' and rule in ('bad_battery','good_battery'):
        batteries=details.get('metadata',{}).get('batteries',[]);events=details.get('events',[])
        if len(batteries)!=10:return False
        decisions=[e for e in events if e['step'] in ('battery','automatic_last_battery')]
        if rule=='bad_battery':
            return wheel['boost']==1 and tuple(batteries[0])==('Regular',2) and len(decisions)==1 and decisions[0].get('color')=='green'
        if rule=='good_battery':
            return bool(decisions) and any(e['step']=='global_double' for e in events) and tuple(batteries[decisions[-1]['index']])==('Regular',100)
    if rule=='storm_top' and wheel['bonus']=='StormBonus' and details.get('choice') is not None:
        events=[e for e in details.get('events',[]) if e['step']=='strike']
        if details['choice']>=len(events):return False
        event=events[details['choice']]
        return 0 in event['regular_indices']
    if wheel['bonus']=='HotSpot' and details.get('choice') is not None:
        options=details.get('options',[]);choice=details['choice']
        if choice>=len(options):return False
        maximum=max(options)
        if rule=='eagle':return details.get('choice_method')=='manual' and options[choice]==maximum and options.count(maximum)==1
        if rule=='coincidence':return details.get('choice_method')=='random' and options[choice]==maximum and choice in details.get('metadata',{}).get('doubled_cells',[])
    return False


class Achievements:
    def __init__(self, directory):
        self.directory=Path(directory)
        self.path=self.directory/'achievements.csv'
        catalog=Path(__file__).with_name('achievements.csv')
        if self.path.resolve()==catalog.resolve():raise ValueError('Save directory overlaps the achievement catalog')
        with catalog.open(encoding='utf-8-sig',newline='') as source:
            self.catalog=list(csv.DictReader(source))
        self.fields=list(self.catalog[0])+list(PROGRESS)
        self.rows=[]
        with self._lock():
            self.rows=self._read()
            self._write(self.rows)

    @property
    def count(self):
        known={row['id'] for row in self.catalog}
        return sum(bool(row.get('unlocked_at')) for row in self.rows if row['id'] in known)

    @property
    def total_stars(self):
        return sum(row['stars'] for row in self.public() if row['unlocked_at'])

    @contextmanager
    def _lock(self):
        # Serialize multiple running game instances before merging CSV unlocks.
        with (self.directory/'achievements.lock').open('a+b') as lock:
            if lock.tell()==0:lock.write(b'0');lock.flush()
            lock.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(lock.fileno(),msvcrt.LK_LOCK,1)
            else:
                import fcntl
                fcntl.flock(lock,fcntl.LOCK_EX)
            try:yield
            finally:
                lock.seek(0)
                if os.name=='nt':msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
                else:fcntl.flock(lock,fcntl.LOCK_UN)

    def _read(self):
        saved={}
        if self.path.exists():
            with self.path.open(encoding='utf-8-sig',newline='') as source:
                reader=csv.DictReader(source)
                if not reader.fieldnames or 'id' not in reader.fieldnames:raise ValueError('Invalid achievements CSV')
                for row in reader:
                    if not row.get('id') or row['id'] in saved:raise ValueError('Duplicate or missing achievement ID')
                    saved[row['id']]=row
        # Legacy bankroll unlocks prove their old numeric threshold, not their Roman tier.
        bankroll=[row for row in saved.values() if row.get('rule')=='bankroll' and row.get('unlocked_at') and row.get('target','').isdigit()]
        rows=[]
        for row in self.catalog:
            progress=saved.get(row['id'],{})
            if row['rule']=='bankroll' and not progress.get('unlocked_at'):
                candidates=[old for old in bankroll if int(old['target'])>=int(row['target'])]
                if candidates:progress=min(candidates,key=lambda old:old['unlocked_at'])
            rows.append(dict(row,**{key:progress.get(key,'') for key in PROGRESS}))
        known={row['id'] for row in self.catalog}
        rows.extend(row for key,row in saved.items() if key not in known)
        return rows

    def _write(self, rows):
        name=None
        try:
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8-sig',newline='',dir=self.directory,delete=False) as output:
                name=output.name
                writer=csv.DictWriter(output,fieldnames=self.fields,extrasaction='ignore')
                writer.writeheader();writer.writerows(rows)
                output.flush();os.fsync(output.fileno())
            os.replace(name,self.path)
        finally:
            if name and Path(name).exists():Path(name).unlink()

    def unlock(self, ids, at, save, sequence=0):
        if not ids:return []
        with self._lock():
            rows=self._read();new=[]
            for row in rows:
                if row['id'] in ids and not row.get('unlocked_at'):
                    row.update(unlocked_at=at,save_name=save,round_sequence=str(sequence));new.append(dict(row))
            if new:self._write(rows)
            self.rows=rows
            return new

    def record(self, history, mode, save):
        record=history[-1]
        ids={row['id'] for row in self.catalog if eligible(row['rule'],row['target'],history,mode)}
        return self.unlock(ids,record['settled_at'],save,record['sequence'])

    def reconcile(self, only_path=None):
        """Recover unlocks from committed ledgers, including interrupted CSV writes."""
        archives=[];new=[]
        for path in ([only_path] if only_path else self.directory.glob('*.sqlite')):
            try:archives.append((path.name,read_session(path,achievements_only=True)))
            except (ValueError,OSError,sqlite3.DatabaseError,TypeError,KeyError):continue
        for name,archive in sorted(archives,key=lambda item:item[1]['session']['created_at']):
            activation=archive['session'].get('degenerate_activated_at')
            ape_activation=archive['session'].get('ape_activated_at')
            if activation:new.extend(self.unlock({'degenerate'},activation,name))
            history=[]
            settled_low=archive['session']['starting_balance']
            for record in archive['rounds']:
                history.append(record);history=history[-10:]
                record['payload']['result']['details'].setdefault('balance_floor',archive['session']['balance_floor'] if archive['session']['balance_floor'] is not None else -archive['session']['debt_limit'])
                record['payload']['result']['details'].setdefault('ape_mode',bool(ape_activation and datetime.fromisoformat(record['settled_at'])>=datetime.fromisoformat(ape_activation)))
                record['payload']['result']['details'].setdefault('settled_low_before',settled_low)
                mode=record['payload']['result']['details'].get('degenerate_mode',bool(activation and datetime.fromisoformat(record['settled_at'])>=datetime.fromisoformat(activation)))
                new.extend(self.record(history,mode,name))
                settled_low=min(settled_low,record['balance_after'])
        return new

    def public(self):
        with self._lock():self.rows=self._read()
        known={row['id'] for row in self.catalog}
        return sorted([dict(row,stars=int(row['stars'])) for row in self.rows if row['id'] in known],key=lambda row:row['stars'])
