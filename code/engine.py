"""Deterministic decision engine for AdOracle.

Builds one candidate per (scope, ad) from cutoff-aware evidence, applies the
request policy (see policy.py) and returns an exact allocation in cents.
No model call happens here and no sample answer is read here.
"""
import re
from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR

from evidence import Evidence

NON_SIGNED = re.compile(r'operational dashboard|provisional|placeholder|planning (deck|attribution)', re.I)
OPS = {'<=': lambda a, b: a <= b, '>=': lambda a, b: a >= b, '<': lambda a, b: a < b,
       '>': lambda a, b: a > b, '=': lambda a, b: a == b, '==': lambda a, b: a == b}


def dec(x):
    return Decimal(str(x))


def cents(x):
    return int((dec(x) * 100).to_integral_value(rounding=ROUND_FLOOR))


def pick_outcome(reports, event):
    """Latest visible signed qualifying-outcome report for the success event.

    Operational/provisional exports never replace a signed count, even when
    they are newer. A later open review (count null) does replace an older count.
    """
    rows = [r for r in reports if r['stage'] == 'outcome' and r['event'] == event]
    signed = [r for r in rows if not NON_SIGNED.search(r['measurement_definition'] or '')]
    pool = signed or rows
    if not pool:
        return None, [r for r in rows]
    best = max(pool, key=lambda r: (r['reported_on'], r['report_id']))
    return best, [r for r in rows if r is not best]


def pick_secondary(reports, metric):
    rows = [r for r in reports if r['metric'] == metric]
    if not rows:
        return None
    return max(rows, key=lambda r: (r['reported_on'], r['numerator'] is not None, r['report_id']))


def load_case(E: Evidence, case_id):
    """Evidence bundle plus the raw visible report history for each delivery."""
    e = E.get_case_evidence(case_id)
    req = e['request']
    for rec in e['deliveries'] + e['comparison_extra_deliveries']:
        did = rec['delivery']['delivery_id']
        rec['all_outcomes'] = E.query('get_outcome_history', '''SELECT * FROM outcome_reports.outcome_reports
            WHERE delivery_id=? AND reported_on<=? ORDER BY reported_on, report_id''', (did, req['as_of']))
        rec['all_secondary'] = E.query('get_secondary_history', '''SELECT * FROM secondary_reports.secondary_reports
            WHERE delivery_id=? AND reported_on<=? ORDER BY reported_on, report_id''', (did, req['as_of']))
    e['retrieval_trace'] = E.trace.copy()
    return e


def delivery_facts(req, rec):
    """Per-delivery confirmed counts used for arms, references and pooling."""
    d = rec['delivery']
    out, other = pick_outcome(rec['all_outcomes'], req['success_event'])
    sec = pick_secondary(rec['all_secondary'], req['secondary_metric'])
    q = out['count'] if out else None
    num = sec['numerator'] if sec else None
    den = sec['denominator'] if sec else None
    return {'delivery_id': d['delivery_id'], 'scope_id': d['scope_id'], 'ad_id': d['ad_id'],
            'date': d['delivery_date'], 'spend': dec(d['spend_usd']), 'impressions': d['impressions'],
            'clicks': d['clicks'], 'video_starts': d.get('video_starts'), 'outcome': out, 'other_outcomes': other,
            'secondary': sec, 'q': q, 'num': num, 'den': den,
            'funnel': [r for r in rec['outcomes'] if r['stage'] == 'funnel'],
            'extra_secondary': [r for r in rec['secondary_reports'] if r['metric'] != req['secondary_metric']],
            'video_segments': rec['video_segments'], 'ad_source': d.get('ad_source'),
            'outside_case': bool(rec.get('outside_case'))}


def meets(op, num, den, limit):
    return OPS[op](dec(num) * 100, dec(limit) * den)


def build_candidates(e, policy):
    req = e['request']
    budget = cents(req['budget_usd'])
    scopes = {s['scope_id']: s for s in e['scopes']}
    op, limit = req['secondary_operator'], dec(req['secondary_limit_pct'])
    groups = defaultdict(list)
    for rec in e['deliveries']:
        f = delivery_facts(req, rec)
        groups[(f['scope_id'], f['ad_id'])].append(f)
    visible = defaultdict(list)
    for l in e['known_ad_limits']:
        visible[(l['scope_id'], l['ad_id'])].append(l)
    cands = []
    for (sid, aid), fs in sorted(groups.items()):
        scope = scopes[sid]
        why = []
        if scope['eligible'] != 1:
            why.append('ineligible_scope')
        if any(f['ad_source'] != 'campaign' for f in fs):
            why.append('not_client_ad')
        if f'{sid}/{aid}' in policy.get('exclude_pairs', []):
            why.append(policy.get('exclude_reasons', {}).get(f'{sid}/{aid}', 'request_specific_exclusion'))
        spend = sum((f['spend'] for f in fs), Decimal(0))
        q_ok = all(f['q'] is not None for f in fs)
        q = sum(f['q'] for f in fs) if q_ok else None
        if not all(f['outcome'] is not None for f in fs):
            q_status = 'unavailable'
        elif not q_ok:
            q_status = 'pending' if all(f['q'] is not None or f['outcome']['settles_on'] for f in fs) else 'unavailable'
        else:
            q_status = 'confirmed'
        if q_status != 'confirmed':
            why.append('qualifying_outcome_not_confirmed')
        elif q == 0:
            why.append('zero_confirmed_outcomes')
        elif q < policy.get('min_outcomes', 0):
            why.append('below_minimum_outcomes')
        secs = [f['secondary'] for f in fs]
        num = den = None
        m = None
        if all(s is not None and s['numerator'] is not None and s['denominator'] for s in secs):
            num = sum(s['numerator'] for s in secs)
            den = sum(s['denominator'] for s in secs)
            m = meets(op, num, den, limit)
            s_status = 'confirmed'
        elif any(s is None for s in secs):
            s_status = 'unavailable'
        elif any(s['numerator'] is None for s in secs):
            s_status = 'pending' if all(s['numerator'] is not None or s['settles_on'] for s in secs) else 'unavailable'
        else:
            s_status = 'unavailable'
        if m is not True:
            why.append('secondary_limit_failed' if m is False else 'secondary_not_confirmed')
        if policy.get('zero_other_metrics'):
            for f in fs:
                for x in f['extra_secondary']:
                    if x['numerator'] is None or x['numerator'] != 0:
                        why.append('separate_zero_requirement_failed')
        worst = policy.get('worst_case_extra', {}).get(aid)
        if worst is not None and num is not None and den:
            if not meets(op, num + worst, den, limit):
                why.append('worst_case_secondary_failed')
        # Limits: records visible at the cutoff and effective by the deadline.
        # The latest effective record supersedes earlier ones for the same pair.
        lim = [l for l in visible[(sid, aid)] if l['effective_on'] <= req['decision_deadline']]
        lim.sort(key=lambda l: (l['effective_on'], l['reported_on'], l['limit_id']))
        active = lim[-1] if lim else None
        scope_cap = budget if scope['max_spend_usd'] is None else min(budget, cents(scope['max_spend_usd']))
        cap = scope_cap
        if active:
            if active['max_spend_usd'] is not None:
                cap = min(cap, cents(active['max_spend_usd']))
            if active['remaining_capacity'] is not None:
                if active['remaining_capacity'] == 0:
                    cap = 0
                elif q and spend > 0:
                    cap = min(cap, cents(dec(active['remaining_capacity']) * spend / q))
        if cap <= 0:
            why.append('no_remaining_capacity')
        if spend <= 0:
            why.append('no_positive_historical_spend')
        unit_value = None
        score = dec(q) / spend if q and spend > 0 else None
        net = None
        if req['objective'] == 'net_value':
            raw = policy.get('contribution_per_outcome', {}).get(aid, req.get('outcome_value_usd'))
            if raw in (None, ''):
                why.append('missing_signed_contribution_terms')
                score = None
            else:
                unit_value = dec(raw) - dec(req.get('incentive_cost_usd') or 0)
                if q is not None:
                    net = q * unit_value - spend
                if score is not None:
                    score = score * unit_value - 1
                    if score <= 0:
                        why.append('nonpositive_projected_net_value')
        cands.append({'scope_id': sid, 'ad_id': aid, 'region': scope['region'], 'facts': fs,
                      'spend': spend, 'q': q, 'q_status': q_status, 'num': num, 'den': den,
                      's_status': s_status, 'meets': m, 'limits': visible[(sid, aid)], 'active_limit': active,
                      'superseded_limits': lim[:-1], 'future_limits': [l for l in visible[(sid, aid)] if l not in lim],
                      'cap': cap, 'scope_cap': scope_cap, 'unit_value': unit_value, 'net': net,
                      'score': score, 'why': why, 'eligible': not why})
    return cands


def projected(price_c, c):
    """Whole outcomes a fixed price buys at the delivery's historical rate."""
    return int((dec(price_c) / 100 * c['q'] / c['spend']).to_integral_value(rounding=ROUND_FLOOR))


def rank_key(c):
    rate = (dec(c['num']) / c['den']) if c['den'] else Decimal(0)
    return (-c['score'], rate, c['scope_id'], c['ad_id'])


def decide(e, policy=None):
    policy = policy or {}
    req = e['request']
    budget = cents(req['budget_usd'])
    cands = build_candidates(e, policy)
    allocs, notes = [], []
    remaining = budget
    mode = policy.get('mode', 'continuous')
    if mode in ('one_block', 'reservation'):
        best = None
        for c in cands:
            c['block'] = None
            if not c['eligible'] or not c['active_limit'] or c['active_limit']['max_spend_usd'] is None:
                continue
            price = cents(c['active_limit']['max_spend_usd'])
            if price <= 0 or price > budget or price > c['scope_cap']:
                c['why'].append('block_price_exceeds_budget'); c['eligible'] = False
                continue
            n = projected(price, c)
            if mode == 'reservation':
                value = n * c['unit_value'] - dec(price) / 100
                c['block'] = {'price': price, 'projected_outcomes': n, 'projected_net_value': value}
                if value <= 0:
                    c['why'].append('nonpositive_projected_net_value'); c['eligible'] = False
                    continue
                key = (value, n, -price)
            else:
                c['block'] = {'price': price, 'projected_outcomes': n}
                if n <= 0:
                    continue
                key = (n, -price)
            if best is None or key > best[0]:
                best = (key, c)
        if best:
            c = best[1]
            allocs.append((c, c['block']['price']))
            remaining -= c['block']['price']
    elif mode == 'fixed_options':
        choice = policy.get('chosen_option')
        for sid, aid, amount in (choice or {}).get('lines', []):
            c = next((x for x in cands if x['scope_id'] == sid and x['ad_id'] == aid), None)
            if c is not None:
                allocs.append((c, cents(amount)))
                remaining -= cents(amount)
    else:
        available = {}
        for c in cands:
            available[c['scope_id']] = c['scope_cap']
        shared = [dict(g, left=cents(g['cap_usd'])) for g in policy.get('shared_caps', [])]
        for c in sorted((c for c in cands if c['eligible'] and c['score'] is not None and c['score'] > 0), key=rank_key):
            amount = min(remaining, available[c['scope_id']], c['cap'])
            for g in shared:
                if c['ad_id'] in g['ads']:
                    amount = min(amount, g['left'])
            if amount <= 0:
                continue
            allocs.append((c, amount))
            available[c['scope_id']] -= amount
            remaining -= amount
            for g in shared:
                if c['ad_id'] in g['ads']:
                    g['left'] -= amount
    for c in cands:
        c['allocation_c'] = sum(a for x, a in allocs if x is c)
    return {'case_id': req['case_id'], 'candidates': cands, 'allocations': allocs,
            'unallocated_c': remaining, 'budget_c': budget, 'policy': policy, 'notes': notes}


def allocation_rows(result):
    return [{'ad_variant_id': c['ad_id'], 'scope': {'scope_id': c['scope_id']}, 'allocation_usd': num(a / 100)}
            for c, a in result['allocations']]


def num(x):
    """Plain JSON number: ints stay ints, otherwise 2 decimals."""
    x = round(float(x), 2)
    return int(x) if x == int(x) else x
