"""Session statistics derived only from the immutable completed-round ledger."""
from collections import Counter
from fractions import Fraction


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
    series = [{'sequence':0, 'balance':str(peak), 'skipped':False}]
    symbols, boosts = Counter(), Counter()
    for record in rounds:
        balance = record['balance_after']
        peak = max(peak,balance)
        drawdown = max(drawdown,peak-balance)
        series.append({'sequence':record['sequence'], 'balance':str(balance), 'skipped':record['skipped']})
        wheel = record['payload']['result']['wheel']
        symbols[wheel['bonus'] or 'Leaf'] += 1
        if wheel['boost'] > 1:
            boosts[wheel['boost']] += 1
    return {'rounds':len(rounds), 'paid_rounds':len(paid), 'skipped_rounds':len(rounds)-len(paid),
            'winning_paid_rounds':sum(r['payout'] > 0 for r in paid),
            'total_bet':str(wager), 'total_payout':str(payout), 'net':str(payout-wager),
            'starting_balance':str(session['starting_balance']), 'ending_balance':str(session['balance']),
            'gross_return':payout/wager if wager else None,
            'max_drawdown':str(drawdown), 'peak_balance':str(peak),
            'symbols':dict(symbols), 'boosts':dict(boosts), 'balance_series':series,
            'counterfactual':alternate_timelines(archive)}


def round_preview(record):
    return {key:record[key] for key in ('sequence','settled_at','skipped','total_bet','payout','net','balance_after')} | {
        'wheel':record['payload']['result']['wheel'], 'multiplier':record['payload']['result']['multiplier']}
