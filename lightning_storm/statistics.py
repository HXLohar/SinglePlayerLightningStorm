"""Session statistics derived only from the immutable completed-round ledger."""
from collections import Counter
from fractions import Fraction
from .core import SYMBOL_COUNTS


def decimal_points(value):
    """Round rational points to cents (half away from zero), without float loss."""
    value = Fraction(value)*100
    cents = (abs(value.numerator)*2+value.denominator)//(2*value.denominator)
    return ('-' if value < 0 and cents else '')+f'{cents//100}.{cents%100:02d}'


def alternate_timelines(archive):
    return summarize(archive)['counterfactual']


def summarize(archive, *, step=1, detail=None):
    session, rounds = archive['session'], archive['rounds']
    count = paid = winning = wager = payout = 0
    opening = session['starting_balance']
    best = worst = highest = opening
    mean = Fraction(opening)
    incomplete = []
    alternatives = {key:[{'sequence':0,'balance':decimal_points(opening),'skipped':False}]
                    for key in ('best','mean','worst')}
    peak = session['starting_balance']
    drawdown = 0
    series = [{'sequence':0, 'balance':str(peak), 'skipped':False, 'total_bet':'0'}]
    symbols, boosts = Counter(), Counter()
    outcomes={key:{'hits':0,'boosted_hits':0,'max_multiplier':0,'max_payout':'0'} for key in SYMBOL_COUNTS}
    buckets=[0]*8
    for record in rounds:
        balance = record['balance_after']
        peak = max(peak,balance)
        drawdown = max(drawdown,peak-balance)
        count += 1
        seq = record['sequence']
        skipped = record['skipped']
        result = record['payload']['result']
        wheel = result['wheel']
        cost, win, stake = record['total_bet'],record['payout'],record['effective_stake']
        if not skipped:
            paid += 1
            winning += win>0
            wager += cost
            payout += win
            stats = result.get('option_stats')
            if wheel['bonus'] in ('HotSpot','StormBonus') and stake:
                options = result.get('details',{}).get('options')
                if options:
                    stats = min(options),max(options),sum(options),len(options)
                if not stats:
                    incomplete.append(seq)
            else:
                stats = None
            if stats:
                low,high,total,n = stats
                best += stake*high-cost
                worst += stake*low-cost
                mean += Fraction(total*stake,n)-cost
            else:
                best += win-cost
                worst += win-cost
                mean += win-cost
        highest = max(highest,best,worst,mean,balance)
        if detail:
            detail(seq,balance,skipped,cost,best,mean,worst)
        if count%step==0 or count==archive.get('count'):
            point={'sequence':seq,'balance':str(balance),'skipped':skipped,'total_bet':str(cost)}
            if step>1:
                point['cumulative_bet']=str(wager)
            series.append(point)
            for key,value in zip(alternatives,(best,mean,worst)):
                alternatives[key].append({'sequence':seq,'balance':decimal_points(value),'skipped':skipped})
        symbols[wheel['bonus'] or 'Leaf'] += 1
        outcome=outcomes[wheel['bonus'] or 'Leaf']
        outcome['hits']+=1
        outcome['boosted_hits']+=wheel['boost']>1
        if not record['skipped']:
            bucket=0 if win==0 else 1 if 2*win<=cost else 2 if win<cost else 3 if win<3*cost else 4 if win<10*cost else 5 if win<30*cost else 6 if win<100*cost else 7
            buckets[bucket]+=1
            if record['effective_stake']>0:
                outcome['max_multiplier']=max(outcome['max_multiplier'],record['payload']['result']['multiplier'] or 0)
                outcome['max_payout']=str(max(int(outcome['max_payout']),win))
        if wheel['boost'] > 1:
            boosts[wheel['boost']] += 1
    top = max(Fraction(12000),highest*Fraction(105,100))
    top_cents = -(-top.numerator*100//top.denominator)
    alternate = {'series':alternatives, 'missing_option_rounds':incomplete,
            'y_min':'0.00','y_max':decimal_points(Fraction(top_cents,100)),
            'policy':'same actual wagers, skips and wheel outcomes; replace HotSpot/Storm payout only; continue even if hypothetical balance is negative; round display only'}


    for outcome in outcomes.values():
        outcome['percent']=100*outcome['hits']/count if count else 0
    return {'rounds':count, 'paid_rounds':paid, 'skipped_rounds':count-paid,
            'winning_paid_rounds':winning,
            'total_bet':str(wager), 'total_payout':str(payout), 'net':str(payout-wager),
            'starting_balance':str(session['starting_balance']), 'ending_balance':str(session['balance']),
            'gross_return':payout/wager if wager else None,
            'max_drawdown':str(drawdown), 'peak_balance':str(peak),
            'symbols':dict(symbols), 'boosts':dict(boosts), 'outcomes':outcomes,
            'return_distribution':[{'label':label,'count':count,'percent':100*count/paid if paid else 0}
                                   for label,count in zip(('0','(0, 0.5×]','(0.5×, 1×)','[1×, 3×)','[3×, 10×)','[10×, 30×)','[30×, 100×)','[100×, ∞)'),buckets)],
            'balance_series':series,
            'counterfactual':alternate}


def round_preview(record):
    return {key:record[key] for key in ('sequence','settled_at','skipped','total_bet','payout','net','balance_after')} | {
        'wheel':record['payload']['result']['wheel'], 'multiplier':record['payload']['result']['multiplier']}
