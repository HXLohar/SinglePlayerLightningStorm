"""Session statistics derived only from the immutable completed-round ledger."""
from collections import Counter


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
            'symbols':dict(symbols), 'boosts':dict(boosts), 'balance_series':series}


def round_preview(record):
    return {key:record[key] for key in ('sequence','settled_at','skipped','total_bet','payout','net','balance_after')} | {
        'wheel':record['payload']['result']['wheel'], 'multiplier':record['payload']['result']['multiplier']}
