"""Baseline rollout optimizer for evidence.py, with explicit policy overrides.

Continuous allocations in cents, independent per-scope and per-ad caps.
Special booking terms must be supplied by the future request planner; this
module does not infer them from prose or claim final challenge completeness.
"""
import argparse
import csv
import json
from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR
from pathlib import Path


def dec(x):
    return Decimal(str(x))


def cents(x):
    return int((dec(x) * 100).to_integral_value(rounding=ROUND_FLOOR))


def pair_key(scope, ad):
    return f'{scope}/{ad}'


def optimize(e, policy=None):
    """Return baseline allocations, candidate diagnostics and source IDs.

    policy (validated request-specific semantics, not arbitrary model guesses):
      minimum_outcomes: integer
      contribution_per_outcome: {ad_id: dollars BEFORE incentive}
      exclude_pairs: [scope_id/ad_id]
      pool_pairs: [scope_id/ad_id] (only after nonoverlap/comparability audit)
      booking_date: ISO date (defaults to as_of)
    No support yet for indivisible blocks or arbitrary cross-scope constraints.
    """
    policy = policy or {}
    req = e['request']
    budget = cents(req['budget_usd'])
    if budget < 0:
        raise ValueError('negative budget')
    booking = policy.get('booking_date', req['as_of'])
    if not req['as_of'] <= booking <= req['decision_deadline']:
        raise ValueError('booking_date outside decision interval')
    scopes = {s['scope_id']: s for s in e['scopes']}
    groups = defaultdict(list)
    for r in e['deliveries']:
        d = r['delivery']
        groups[(d['scope_id'], d['ad_id'])].append(r)
    limits = defaultdict(list)
    for l in e['known_ad_limits']:
        if l['reported_on'] <= req['as_of'] and l['effective_on'] <= booking:
            limits[(l['scope_id'], l['ad_id'])].append(l)
    scope_caps = {sid: min(budget, cents(s['max_spend_usd'])) if s['max_spend_usd'] is not None else budget for sid,s in scopes.items()}
    candidates = []
    for (sid, aid), rows in sorted(groups.items()):
        key = pair_key(sid, aid)
        # Never discard an inconvenient delivery or double count an unknown cohort.
        why = []
        if len(rows) > 1 and key not in policy.get('pool_pairs', []):
            why.append('multiple_deliveries_need_pooling_audit')
        scope = scopes[sid]
        if scope.get('case_id') != req['case_id'] or scope['eligible'] != 1:
            why.append('ineligible_scope')
        if any(r['delivery']['ad_source'] != 'campaign' or r['delivery']['campaign_id'] != req['campaign_id'] for r in rows):
            why.append('not_client_ad')
        if key in policy.get('exclude_pairs', []):
            why.append('request_specific_exclusion')
        reports = [next((o for o in r['outcomes'] if o['event']==req['success_event'] and o['stage']=='outcome'), None) for r in rows]
        sr = [next((s for s in r['secondary_reports'] if s['metric']==req['secondary_metric']), None) for r in rows]
        spend = sum((dec(r['delivery']['spend_usd']) for r in rows), Decimal(0))
        confirmed = all(o is not None and o['count'] is not None for o in reports)
        q = sum(o['count'] for o in reports) if confirmed else None
        if not confirmed:
            why.append('qualifying_outcome_not_confirmed')
        elif q == 0:
            why.append('zero_confirmed_outcomes')
        elif q < policy.get('minimum_outcomes', 0):
            why.append('below_minimum_outcomes')
        if spend <= 0:
            why.append('no_positive_historical_spend')
        num = den = None
        rate = None
        meets = None
        if all(s is not None and s['numerator'] is not None and s['denominator'] is not None and s['denominator'] > 0 for s in sr):
            num = sum(s['numerator'] for s in sr)
            den = sum(s['denominator'] for s in sr)
            rate = dec(num)*100/den
            op = req['secondary_operator']; limit = dec(req['secondary_limit_pct']); lhs = dec(num)*100; rhs = limit*den
            meets = {'<=': lhs<=rhs, '>=': lhs>=rhs, '<': lhs<rhs, '>': lhs>rhs, '==': lhs==rhs, '=': lhs==rhs}[op]
            if len({s['window_days'] for s in sr}) > 1:
                why.append('incompatible_secondary_windows')
        if meets is not True:
            why.append('secondary_limit_failed' if meets is False else 'secondary_not_confirmed')
        cap = scope_caps[sid]
        relevant_limits = limits[(sid,aid)]
        # No explicit supersession key in schema: enforce all currently applicable
        # records conservatively. Flag multiple records for review.
        for l in relevant_limits:
            if l['max_spend_usd'] is not None:
                cap = min(cap, cents(l['max_spend_usd']))
            if l['remaining_capacity'] is not None:
                if l['remaining_capacity'] == 0:
                    cap = 0
                elif q and spend > 0:
                    cap = min(cap, cents(dec(l['remaining_capacity'])*spend/q))
        if cap <= 0:
            why.append('no_remaining_capacity')
        score = dec(q)/spend if q is not None and spend>0 else None
        if req['objective']=='net_value':
            raw = policy.get('contribution_per_outcome',{}).get(aid,req.get('outcome_value_usd'))
            if raw in (None,''):
                why.append('missing_signed_contribution_terms'); score=None
            elif score is not None:
                score=score*(dec(raw)-dec(req.get('incentive_cost_usd') or 0))-1
                if score <= 0:
                    why.append('nonpositive_projected_net_value')
        elif req['objective'] not in ('cost_per_outcome','max_confirmed_outcomes'):
            why.append('unsupported_objective'); score=None
        source_ids=[r['delivery']['delivery_id'] for r in rows]+[o['report_id'] for o in reports if o]+[s['report_id'] for s in sr if s]+[l['limit_id'] for l in relevant_limits]+[sid,aid]
        candidates.append({'ad_variant_id':aid,'scope_id':sid,'region':scope['region'],'delivery_ids':[r['delivery']['delivery_id'] for r in rows], 'historical_spend_usd':float(spend),'qualifying_outcomes':q,'cost_per_outcome_usd':float(spend/q) if q else None,'secondary_numerator':num,'secondary_denominator':den,'secondary_rate_pct':float(rate) if rate is not None else None,'meets_limit':meets,'cap_usd':cap/100,'score':float(score) if score is not None else None,'eligible_for_baseline':not why,'exclusions':why,'review_flags':['multiple_active_limits_review_supersession'] if len(relevant_limits)>1 else [],'source_ids':source_ids,'_score':score,'_cap':cap})
    remaining=budget; allocations=[]; available=scope_caps.copy()
    for c in sorted((c for c in candidates if c['eligible_for_baseline'] and c['_score'] is not None and c['_score']>0),key=lambda c:(-c['_score'],c['scope_id'],c['ad_variant_id'])):
        sid=c['scope_id']; amount=min(remaining,available[sid],c['_cap'])
        if amount<=0: continue
        allocations.append({'ad_variant_id':c['ad_variant_id'],'scope':{'scope_id':sid},'allocation_usd':amount/100})
        available[sid]-=amount;remaining-=amount
    for c in candidates:
        del c['_score'];del c['_cap']
    return {'case_id':req['case_id'],'allocations_json':allocations,'unallocated_budget_usd':remaining/100,'candidates':candidates,'baseline_only':True,'policy':policy}


def allocation_map(allocations):
    result=defaultdict(int)
    for a in allocations:
        result[(a['scope']['scope_id'],a['ad_variant_id'])]+=cents(a['allocation_usd'])
    return dict(result)


def benchmark(engine, dataset):
    rows=[]
    with (dataset/'sample_output.csv').open(encoding='utf-8-sig',newline='') as f:
        for target in csv.DictReader(f):
            r=optimize(engine.get_case_evidence(target['case_id']))
            exp=json.loads(target['allocations_json'])
            match=allocation_map(exp)==allocation_map(r['allocations_json']) and cents(target['unallocated_budget_usd'])==cents(r['unallocated_budget_usd'])
            rows.append({'case_id':target['case_id'],'allocation_exact_match':match,'expected':exp,'actual':r['allocations_json'],'expected_unallocated':float(target['unallocated_budget_usd']),'actual_unallocated':r['unallocated_budget_usd'],'candidate_diagnostics':r['candidates'] if not match else []})
    return {'metric':'exact allocation and unallocated budget match only; not full agent evaluation','total':len(rows),'matches':sum(r['allocation_exact_match'] for r in rows),'cases':rows}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset',type=Path,default=Path(__file__).resolve().parents[1]/'dataset')
    p.add_argument('--policy',type=Path)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--case');g.add_argument('--evidence-json',type=Path);g.add_argument('--samples',action='store_true')
    a=p.parse_args();policy=json.loads(a.policy.read_text(encoding='utf-8-sig')) if a.policy else None
    if a.evidence_json:
        result=optimize(json.loads(a.evidence_json.read_text(encoding='utf-8-sig')),policy)
    else:
        from evidence import Evidence
        engine=Evidence(a.dataset)
        try:
            result=benchmark(engine,a.dataset) if a.samples else optimize(engine.get_case_evidence(a.case),policy)
        finally:
            engine.close()
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))

if __name__=='__main__': main()