"""Streaming archive statistics and bounded chart transfers."""
from contextlib import closing
import json
import sqlite3
import zlib

from .core import read_session
from .statistics import summarize, decimal_points, round_preview


def preview_row(row):
    data = json.loads(row['payload'])
    if isinstance(data,list):
        number,bonus,boost,multiplier,stats = data
        result = {'wheel':{'number':number,'bonus':bonus,'boost':boost},
                  'multiplier':multiplier,'option_stats':stats}
    else:
        result = data['result']
    cost,win = int(row['total_bet']),int(row['payout'])
    return {'sequence':row['sequence'],'settled_at':row['settled_at'],
            'skipped':bool(row['skipped']),'total_bet':cost,'payout':win,'net':win-cost,
            'balance_after':int(row['balance_after']),'effective_stake':int(row['effective_stake']),
            'payload':{'result':result}}


class History:
    def __init__(self,path):
        self.path = path.resolve()
        self.uri = self.path.as_uri()+'?mode=ro'
        meta = read_session(path,metadata_only=True)
        self.session = meta['session']
        self.version = meta['version']
        self.chunks = []
        self.pending = []
        step = 100 if meta['count']>50000 else 1
        with closing(sqlite3.connect(self.uri,uri=True)) as db:
            db.row_factory = sqlite3.Row
            meta['rounds'] = self._records(db)
            self.summary = summarize(meta,step=step,detail=self._append if step>1 else None)
        self._flush()

    def _records(self,db):
        balance = self.session['starting_balance']
        for row in db.execute('SELECT * FROM rounds ORDER BY sequence'):
            record = preview_row(row)
            if int(row['balance_before'])!=balance or balance+record['net']!=record['balance_after']:
                raise ValueError('Inconsistent round ledger')
            balance = record['balance_after']
            yield record
        if balance!=self.session['balance']:
            raise ValueError('Inconsistent save balance')

    def _append(self,seq,balance,skip,cost,best,mean,worst):
        self.pending.append([seq,str(balance),skip,str(cost),str(best),decimal_points(mean),str(worst)])
        if len(self.pending)==10000:
            self._flush()

    def _flush(self):
        if self.pending:
            self.chunks.append(zlib.compress(json.dumps(self.pending,separators=(',',':')).encode(),1))
            self.pending.clear()

    def page(self,page,kind,bonus):
        conditions,params = [],[]
        if kind!='all':
            conditions.append('skipped=?')
            params.append(int(kind=='skipped'))
        if bonus!='all':
            conditions.append("""COALESCE(json_extract(payload,'$[1]'),
                              json_extract(payload,'$.result.wheel.bonus'),'Leaf')=?""")
            params.append(bonus)
        where = ' WHERE '+' AND '.join(conditions) if conditions else ''
        with closing(sqlite3.connect(self.uri,uri=True)) as db:
            db.row_factory = sqlite3.Row
            count = db.execute('SELECT COUNT(*) FROM rounds'+where,params).fetchone()[0]
            rows = db.execute('SELECT * FROM rounds'+where+' ORDER BY sequence DESC LIMIT 20 OFFSET ?',params+[page*20])
            return {'summary':self.summary,'session':self.session,'name':self.path.name,
                    'records':[round_preview(preview_row(row)) for row in rows],
                    'page':page,'pages':max(1,(count+19)//20),'filtered_rounds':count,
                    'version':self.version,'chart_chunks':len(self.chunks)}
