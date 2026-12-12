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
    balances = {key:Fraction(archive['session']['starting_balance']) for key in ('best','mean','worst')}
    series = {key:[{'sequence':0,'balance':decimal_points(value),'skipped':False}] for key,value in balances.items()}
    highest = Fraction(archive['session']['starting_balance'])
    incomplete = []
    for record in archive['rounds']:
        result = record['payload']['result']
        alternate = result['wheel']['bonus'] in ('HotSpot','StormBonus') and not record['skipped'] and record['effective_stake'] > 0
        options = result['details'].get('options')
        if alternate and not options:
            incomplete.append(record['sequence'])
        multipliers = {'best':max(options),'mean':Fraction(sum(options),len(options)),'worst':min(options)} if alternate and options else None
        for key in balances:
            payout = record['effective_stake']*multipliers[key] if multipliers else record['payout']
            if not record['skipped']:
                balances[key] += payout-record['total_bet']
            highest = max(highest,balances[key],record['balance_after'])
            series[key].append({'sequence':record['sequence'],'balance':decimal_points(balances[key]),'skipped':record['skipped']})
    top = max(Fraction(12000),highest*Fraction(105,100))
    top_cents = -(-top.numerator*100//top.denominator)
    return {'series':series, 'missing_option_rounds':incomplete,
            'y_min':'0.00','y_max':decimal_points(Fraction(top_cents,100)),
            'policy':'same actual wagers, skips and wheel outcomes; replace HotSpot/Storm payout only; continue even if hypothetical balance is negative; round display only'}


def summarize(archive):
    session, rounds = archive['session'], archive['rounds']
    paid = [r for r in rounds if not r['skipped']]
    wager = sum(r['total_bet'] for r in paid)
    payout = sum(r['payout'] for r in paid)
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
        series.append({'sequence':record['sequence'], 'balance':str(balance), 'skipped':record['skipped'], 'total_bet':str(record['total_bet'])})
        wheel = record['payload']['result']['wheel']
        symbols[wheel['bonus'] or 'Leaf'] += 1
        outcome=outcomes[wheel['bonus'] or 'Leaf']
        outcome['hits']+=1
        outcome['boosted_hits']+=wheel['boost']>1
        if not record['skipped']:
            cost=record['total_bet'];win=record['payout']
            bucket=0 if win==0 else 1 if 2*win<=cost else 2 if win<cost else 3 if win<3*cost else 4 if win<10*cost else 5 if win<30*cost else 6 if win<100*cost else 7
            buckets[bucket]+=1
            if record['effective_stake']>0:
                outcome['max_multiplier']=max(outcome['max_multiplier'],record['payload']['result']['multiplier'] or 0)
                outcome['max_payout']=str(max(int(outcome['max_payout']),win))
        if wheel['boost'] > 1:
            boosts[wheel['boost']] += 1
    for outcome in outcomes.values():
        outcome['percent']=100*outcome['hits']/len(rounds) if rounds else 0
    return {'rounds':len(rounds), 'paid_rounds':len(paid), 'skipped_rounds':len(rounds)-len(paid),
            'winning_paid_rounds':sum(r['payout'] > 0 for r in paid),
            'total_bet':str(wager), 'total_payout':str(payout), 'net':str(payout-wager),
            'starting_balance':str(session['starting_balance']), 'ending_balance':str(session['balance']),
            'gross_return':payout/wager if wager else None,
            'max_drawdown':str(drawdown), 'peak_balance':str(peak),
            'symbols':dict(symbols), 'boosts':dict(boosts), 'outcomes':outcomes,
            'return_distribution':[{'label':label,'count':count,'percent':100*count/len(paid) if paid else 0}
                                   for label,count in zip(('0','(0, 0.5×]','(0.5×, 1×)','[1×, 3×)','[3×, 10×)','[10×, 30×)','[30×, 100×)','[100×, ∞)'),buckets)],
            'balance_series':series,
            'counterfactual':alternate_timelines(archive)}


def round_preview(record):
    return {key:record[key] for key in ('sequence','settled_at','skipped','total_bet','payout','net','balance_after')} | {
        'wheel':record['payload']['result']['wheel'], 'multiplier':record['payload']['result']['multiplier']}
