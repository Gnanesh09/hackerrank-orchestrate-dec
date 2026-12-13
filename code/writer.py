"""Builds every output.csv field from an engine result.

All numbers come from the engine. Prose pieces (rationale, creative
recommendations, proposed comparisons) have deterministic versions here and
may be replaced by validated model text in pipeline.py.
"""
import json
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from engine import num, delivery_facts, dec

COLUMNS = ['case_id', 'allocations_json', 'unallocated_budget_usd', 'decision_metrics_json',
           'creative_recommendations_json', 'comparisons_json', 'evidence_refs_json', 'rationale']
WHY = {
    'ineligible_scope': 'its scope is not eligible for this request',
    'not_client_ad': 'it is not one of the client’s own ads',
    'request_specific_exclusion': 'the request rules it out',
    'creative_clearance_failed': 'its creative does not meet the signed placement requirement',
    'pooling_not_supported': 'its deliveries cannot be pooled on the audit evidence',
    'qualifying_outcome_not_confirmed': 'its qualifying outcome count is not confirmed by the cutoff',
    'zero_confirmed_outcomes': 'it has zero confirmed qualifying outcomes',
    'below_minimum_outcomes': 'it is below the required minimum of confirmed outcomes',
    'secondary_limit_failed': 'it misses the secondary limit',
    'secondary_not_confirmed': 'its secondary report is not settled by the cutoff',
    'separate_zero_requirement_failed': 'it fails the separate zero-incident requirement',
    'worst_case_secondary_failed': 'it misses the secondary limit in the worst case',
    'no_remaining_capacity': 'it has no remaining capacity',
    'no_positive_historical_spend': 'it has no historical spend to project from',
    'missing_signed_contribution_terms': 'no signed contribution terms are available',
    'nonpositive_projected_net_value': 'its projected net value is not positive',
    'block_price_exceeds_budget': 'its indivisible booking does not fit the budget',
}


def r2(x):
    return float(Decimal(str(x)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def usd(x):
    x = r2(x)
    return f'${int(x):,}' if x == int(x) else f'${x:,.2f}'


def day(s):
    d = date.fromisoformat(s)
    return f'{d.strftime("%b")} {d.day}'


def label(name):
    return (name or '').replace('_', ' ')


WANTS_TEST = re.compile(r'\b(propos\w+|follow-up|rerun|A/B|experiment|(future|next|controlled|two-arm|copy|creative|'
                        r'opening-shot|delivery-message|verification-message) test|clean comparison|revise the comparison|'
                        r'how (would you|to) test|test a single|single (creative|opening) edit|what to test|testable sentence)\b', re.I)


def relevant(result):
    """Candidates that affect the decision: eligible scopes, experiment arms and the named reference delivery."""
    keep = result.get('keep_deliveries', set())
    rows = [c for c in result['candidates'] if 'ineligible_scope' not in c['why'] or any(f['delivery_id'] in keep for f in c['facts'])]
    return rows or result['candidates']


def video_recommendation(result, e):
    """Grounded fallback: move the segment with the best CTA click rate to the opening."""
    targets = [c for c, _ in result['allocations']] or [c for c in result['candidates'] if 'ineligible_scope' not in c['why']]
    for c in targets:
        best = None
        for f in c['facts']:
            for s in f['video_segments']:
                if s['cta_clicks'] is None or not s['playbacks_at_start'] or s['segment_start_ms'] == 0:
                    continue
                rate = s['cta_clicks'] / s['playbacks_at_start']
                first = next((x for x in f['video_segments'] if x['segment_start_ms'] == 0 and x['cta_clicks'] is not None and x['playbacks_at_start']), None)
                if first and rate <= first['cta_clicks'] / first['playbacks_at_start']:
                    continue
                if best is None or rate > best[0]:
                    best = (rate, s)
        if best:
            s = best[1]
            ts = lambda ms: f'{ms // 60000:02d}:{ms % 60000 / 1000:04.1f}'.replace('.0', '')
            ref = f'{ts(s["segment_start_ms"])}–{ts(s["segment_end_ms"])}'
            return c, {'ad_variant_id': c['ad_id'], 'element': 'video opening', 'reference': ref,
                       'proposed_change': f'Open with the footage now at {ref}.',
                       'reason': f'That segment drew {s["cta_clicks"]} CTA clicks from {s["playbacks_at_start"]:,} playbacks, the best rate in the cut. Test it up front before switching.',
                       'source_id': s['segment_report_id']}, s
    return None


def metrics(result, req):
    rows = []
    order = sorted(relevant(result), key=lambda c: (-c['allocation_c'], c['scope_id'], c['ad_id']))
    for c in order:
        if c['q_status'] != 'confirmed':
            value = None
        elif req['objective'] == 'cost_per_outcome':
            value = r2(c['spend'] / c['q']) if c['q'] else None
        elif req['objective'] == 'net_value':
            value = r2(c['net']) if c['net'] is not None else None
        else:
            value = c['q']
        unit = 'count' if req['objective'] == 'max_confirmed_outcomes' else 'USD'
        sec = {'name': req['secondary_metric'], 'unit': 'percent',
               'value': r2(dec(c['num']) * 100 / c['den']) if c['s_status'] == 'confirmed' else None,
               'status': c['s_status'], 'limit': num(req['secondary_limit_pct']),
               'operator': req['secondary_operator'], 'meets_limit': c['meets']}
        if c['s_status'] == 'confirmed':
            sec['numerator'], sec['denominator'] = c['num'], c['den']
        rows.append({'ad_variant_id': c['ad_id'], 'scope': {'scope_id': c['scope_id']},
                     'spend_usd': num(c['spend']), 'qualifying_outcomes': c['q'],
                     'primary': {'name': req['objective'], 'unit': unit, 'value': value, 'status': c['q_status']},
                     'secondary': sec})
    return rows


def objective_text(req):
    ev = label(req['success_event'])
    return {'cost_per_outcome': f'Lower cost per {ev}', 'net_value': f'Maximize net value from {ev}',
            'max_confirmed_outcomes': f'Maximize confirmed results for {ev}'}[req['objective']]


def evidence_refs(result, e):
    req = e['request']
    refs, seen = [], set()

    def add(sid, detail):
        if sid and sid not in seen:
            seen.add(sid)
            refs.append({'source_id': sid, 'detail': detail})

    add(req['case_id'], f'{objective_text(req)}. The budget is {usd(req["budget_usd"])} and the evidence cutoff is {day(req["as_of"])}.')
    scopes = {s['scope_id']: s for s in e['scopes']}
    sec_name = label(req['secondary_metric']).capitalize()
    order = sorted(relevant(result), key=lambda c: (-c['allocation_c'], 'ineligible_scope' in c['why'], c['scope_id'], c['ad_id']))
    keep = result.get('keep_deliveries', set())
    for c in order:
        s = scopes[c['scope_id']]
        if s['eligible'] == 1:
            cap = f' Spend cap {usd(s["max_spend_usd"])}.' if s['max_spend_usd'] is not None else ''
            add(c['scope_id'], f'Eligible placement in {s["region"]}.{cap}')
        else:
            add(c['scope_id'], f'{s["region"]} scope is not eligible for this request.')
        for f in c['facts']:
            o = f['outcome']
            if o:
                if o['count'] is None:
                    add(o['report_id'], f'{c["region"]} qualifying outcome for {c["ad_id"]} is pending.'
                        + (f' Expected {day(o["settles_on"])}.' if o['settles_on'] else ''))
                else:
                    add(o['report_id'], f'{c["region"]} qualifying outcome report for {c["ad_id"]}: {o["count"]} confirmed.')
            for x in f['other_outcomes']:
                add(x['report_id'], f'Not used for {c["ad_id"]}: {"non-signed export" if x["reported_on"] >= (o or x)["reported_on"] else "superseded by a later signed report"}'
                    + (f' ({x["count"]}).' if x['count'] is not None else '.'))
            sr = f['secondary']
            if sr:
                if sr['numerator'] is None:
                    add(sr['report_id'], f'{sec_name} is pending.' + (f' Expected {day(sr["settles_on"])}.' if sr['settles_on'] else ''))
                else:
                    add(sr['report_id'], f'{sec_name} was {sr["numerator"]} of {sr["denominator"]} over {sr["window_days"]} days.')
        a = c['active_limit']
        if a:
            add(a['limit_id'], (a['reason'] or '').strip()[:220] or f'Limit for {c["ad_id"]}.')
        for l in c['superseded_limits']:
            add(l['limit_id'], f'Superseded by {a["limit_id"]}, effective {day(a["effective_on"])}.')
        for l in c['future_limits']:
            add(l['limit_id'], f'Takes effect {day(l["effective_on"])}, after the {day(req["decision_deadline"])} deadline. Not applied.')
    for c in order:
        for f in c['facts']:
            extra = f', {f["impressions"]:,} impressions, {f["clicks"]:,} clicks' if f['impressions'] is not None and f['clicks'] is not None else ''
            add(f['delivery_id'], f'{c["ad_id"]} ran in {c["region"]} on {day(f["date"])}. {usd(f["spend"])} spent{extra}.')
    for comp in sorted({x['comparison_id'] for x in e['comparisons']}):
        add(comp, 'Completed comparison for this request.')
    ads = {a['ad_id']: a for a in e['catalog']}
    if len(order) <= 4 or re.search(r'\b(creative|copy|caption|artwork|footage|opening|sentence|still|cut)\b', req['question'], re.I):
        for c in order:
            a = ads.get(c['ad_id'])
            if a and 'ineligible_scope' not in c['why']:
                add(a['ad_id'], 'Creative: ' + re.sub(r'\s+', ' ', a['ad_copy'] or a['media_path'] or '')[:160])
    for rec in result.get('creative_recs', []):
        a = ads.get(rec.get('ad_variant_id'))
        if a:
            add(a['ad_id'], 'Current creative: ' + re.sub(r'\s+', ' ', a['ad_copy'] or a['media_path'] or '')[:160])
        if rec.get('source_id') and str(rec['source_id']).startswith('video-segment'):
            add(rec['source_id'], f'Segment {rec.get("reference", "")} cited for the creative recommendation.')
    return refs


def split_list(text):
    text = re.sub(r'^.*?:\s*', '', text or '') if ':' in (text or '')[:60] else (text or '')
    parts = re.split(r',\s*(?:and\s+)?|\s+and\s+', text.strip().rstrip('.'))
    return [p.strip() for p in parts if p.strip()]


def analyzed_comparisons(result, e):
    req = e['request']
    by_id = {}
    for row in e['comparisons']:
        by_id.setdefault(row['comparison_id'], []).append(row)
    facts = {}
    for rec in e['deliveries'] + e['comparison_extra_deliveries']:
        f = delivery_facts(req, rec)
        facts[f['delivery_id']] = f
    out = []
    for cid, rows in by_id.items():
        arms = sorted({r['arm_id'] for r in rows})
        varied = []
        for r in rows:
            t = (r['changed_element'] or '').strip()
            if t and not re.search(r'retains the original|control', t, re.I) and t not in varied:
                varied.append(t)
        bits = []
        confounded = len(varied) > 1
        for arm in arms:
            fs = [facts[r['delivery_id']] for r in rows if r['arm_id'] == arm and r['delivery_id'] in facts]
            if not fs:
                continue
            spend = sum(f['spend'] for f in fs)
            if any(f['q'] is None for f in fs):
                bits.append(f'{arm} ({fs[0]["ad_id"]}) has no confirmed outcome count at the cutoff')
                continue
            q = sum(f['q'] for f in fs)
            s = f'{arm} ({fs[0]["ad_id"]}) spent {usd(spend)} for {q} confirmed outcomes'
            if q:
                s += f' at {usd(spend / q)} each'
            if all(f['num'] is not None and f['den'] for f in fs):
                n, d = sum(f['num'] for f in fs), sum(f['den'] for f in fs)
                s += f' with {label(req["secondary_metric"])} {r2(dec(n) * 100 / d):g}%'
            else:
                s += f' and its {label(req["secondary_metric"])} is not settled'
            bits.append(s)
        finding = '. '.join(bits) + '.' if bits else 'Arm results are not available at the cutoff.'
        if confounded:
            finding += ' More than one element changed, so the difference cannot be credited to a single change.'
        out.append({'status': 'analyzed', 'comparison_id': cid, 'arms': arms,
                    'varied': varied or ['see changed element'], 'held_fixed': split_list(rows[0]['held_fixed']),
                    'finding': finding})
    return out


def decision_rule(req):
    goal = {'cost_per_outcome': f'cost per {label(req["success_event"])} falls',
            'net_value': f'net value per dollar from {label(req["success_event"])} rises',
            'max_confirmed_outcomes': f'confirmed {label(req["success_event"])} count rises at equal spend'}[req['objective']]
    return (f'Switch if {goal} and {label(req["secondary_metric"])} stays {req["secondary_operator"]} '
            f'{num(req["secondary_limit_pct"])}% after both arms settle. Otherwise keep the current version.')


def proposed_comparison(result, e, policy, target=None, varied=None):
    req = e['request']
    c = target or (result['allocations'][0][0] if result['allocations'] else None)
    if c is None:
        elig = [x for x in result['candidates'] if 'ineligible_scope' not in x['why']]
        c = elig[0] if elig else None
    if c is None:
        return None
    row = {'status': 'proposed', 'comparison_id': None,
           'arms': [f'Current {c["ad_id"]}', f'{c["ad_id"]} with one change'],
           'varied': [varied or policy.get('draft_test_question') or 'one creative element'],
           'held_fixed': ['audience', 'placement', 'offer', 'CTA', 'delivery dates', 'spend per arm'],
           'decision_rule': decision_rule(req)}
    price = policy.get('test_price')
    if price:
        cost = 2 * price['per_arm_usd'] + price['setup_fee_usd']
        avail = result['unallocated_c'] / 100
        row.update({'estimated_cost_usd': num(cost), 'available_for_test_usd': num(avail), 'fits_budget': cost <= avail})
    return row


def rationale(result, e):
    req = e['request']
    parts = []
    if result['allocations']:
        for c, a in result['allocations']:
            s = f'Fund {c["ad_id"]} in {c["region"]} with {usd(a / 100)}'
            if c['q']:
                s += f': {c["q"]} confirmed outcomes on {usd(c["spend"])}'
                if c['den']:
                    s += f', {label(req["secondary_metric"])} {r2(dec(c["num"]) * 100 / c["den"]):g}% against a {num(req["secondary_limit_pct"])}% limit'
            parts.append(s + '.')
    else:
        parts.append('Do not allocate any budget on the evidence available at the cutoff.')
    skipped = [c for c in result['candidates'] if not c['allocation_c'] and c['why'] and 'ineligible_scope' not in c['why']]
    for c in skipped[:3]:
        parts.append(f'{c["ad_id"]} in {c["region"]} is not funded because {WHY.get(c["why"][0], c["why"][0])}.')
    if result['unallocated_c'] > 0:
        parts.append(f'{usd(result["unallocated_c"] / 100)} stays unallocated because no further eligible capacity remains.')
    return ' '.join(parts)


def build_row(result, e, policy, prose=None):
    req = e['request']
    prose = prose or {}
    comps = analyzed_comparisons(result, e)
    proposed = prose.get('proposed_comparison')
    wants_test = bool(policy.get('test_price') or policy.get('draft_test_question') or policy.get('zero_count_test_ad')
                      or WANTS_TEST.search(req['question']))
    result['keep_deliveries'] = {r['delivery_id'] for r in e['comparisons']} | ({policy['reference_delivery']} if policy.get('reference_delivery') else set())
    recs = prose.get('creative_recommendations') or []
    if not recs and wants_test:
        v = video_recommendation(result, e)
        if v:
            recs = [v[1]]
            if proposed is None:
                proposed = proposed_comparison(result, e, policy, target=v[0], varied='opening scene')
                proposed['arms'] = ['current opening', f'footage from {v[1]["reference"]} shown first']
    result['creative_recs'] = recs
    if proposed is None and wants_test:
        proposed = proposed_comparison(result, e, policy)
    elif proposed is not None:
        base = proposed_comparison(result, e, policy) or {}
        # Budget fields and the decision rule threshold always come from code.
        for k in ('estimated_cost_usd', 'available_for_test_usd', 'fits_budget'):
            if k in base:
                proposed[k] = base[k]
        proposed.update({'status': 'proposed', 'comparison_id': None})
        proposed.setdefault('decision_rule', decision_rule(req))
    if proposed:
        comps.append(proposed)
    from engine import allocation_rows
    j = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':'))
    return {'case_id': req['case_id'], 'allocations_json': j(allocation_rows(result)),
            'unallocated_budget_usd': num(result['unallocated_c'] / 100),
            'decision_metrics_json': j(metrics(result, req)),
            'creative_recommendations_json': j(recs),
            'comparisons_json': j(comps), 'evidence_refs_json': j(evidence_refs(result, e)),
            'rationale': prose.get('rationale') or rationale(result, e)}
