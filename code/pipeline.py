"""AdOracle case pipeline (LangGraph).

retrieve -> policy -> decide -> review (model, optional) -> finalize -> verify

The model never produces numbers that reach the output. It may only
(a) rule out a candidate by quoting a signed limit record or the request, and
(b) write prose: rationale, creative recommendations, one proposed test.
Every model suggestion is validated against the retrieved evidence; anything
that fails validation is dropped and the deterministic result is kept.
"""
import json
import re
from typing import Any, TypedDict

import engine
import llm
import media
import policy as policy_mod
import writer

try:
    from langgraph.graph import StateGraph, END
except ImportError:  # the deterministic path must still run without the dependency
    StateGraph = None

CREATIVE_WORDS = re.compile(r'\b(artwork|creative|footage|image|still|video|cut|frame|caption|crop|render|visible|'
                            r'slot|gallery|tile|shot|copy|CTA|button|displayed?|address)\b', re.I)
GENERIC_LIMIT = re.compile(r'^(Approved local backup capacity|Current approved ceiling|Current signed spend clearance|'
                           r'Earlier provisional|Next allocation window|Next release|Placement approval for this variant|'
                           r'Provisional clearance|Signed placement clearance)', re.I)
SYSTEM = (
    'You review a media-budget decision that was computed by exact code. Totals, counts, rates and caps are already '
    'correct; never recompute or contradict them. Your two jobs:\n'
    '1. exclusions: rule out a candidate ONLY when a signed limit record or the request text states a requirement that '
    'the candidate clearly fails (for example the wrong creative, CTA, crop, video length or shown address; or an '
    'experiment arm whose deliveries cannot be pooled). Quote the exact words from that source. If the evidence does '
    'not clearly decide it, exclude nothing.\n'
    '2. prose for the client: a short plain rationale (2-4 sentences, no jargon, cite real numbers given to you), up to '
    'one creative recommendation grounded in the supplied copy, media notes or video segments, and at most one '
    'proposed A/B test that changes exactly one element.\n'
    'Use only IDs that appear in the input. Reply with JSON only:\n'
    '{"exclusions":[{"ad_id":"","scope_id":"","category":"creative_clearance|request_rule|pooling_invalid",'
    '"source_id":"","quote":""}],"rationale":"","creative_recommendations":[{"ad_variant_id":"","element":"",'
    '"reference":"","proposed_change":"","reason":"","source_id":""}],"proposed_comparison":{"arms":["",""],'
    '"varied":[""],"held_fixed":[""],"decision_rule":""}}\n'
    'Use [] or null where nothing applies.')


class State(TypedDict, total=False):
    case_id: str
    evidence: Any
    policy: dict
    result: Any
    prose: dict
    row: dict
    trace: list
    mode: str
    issues: list
    ctx: Any


def clip(s, n):
    s = re.sub(r'\s+', ' ', s or '').strip()
    return s if len(s) <= n else s[:n - 1] + '…'


def needs_review(e, pol, result):
    """Cases where signed text can change eligibility beyond the parsed rules."""
    reasons = []
    for c in result['candidates']:
        a = c['active_limit']
        if a and 'ineligible_scope' not in c['why'] and not GENERIC_LIMIT.match(a['reason'] or '') \
                and CREATIVE_WORDS.search(a['reason'] or ''):
            reasons.append('limit_text_has_creative_requirement')
            break
    if pol.get('creative_requirement'):
        reasons.append('request_has_creative_requirement')
    arms = {}
    for r in e['comparisons']:
        arms.setdefault(r['arm_id'], set()).add(r['delivery_id'])
    if any(len(v) > 1 for v in arms.values()):
        reasons.append('multi_delivery_arm')
    return reasons


def compact_input(e, pol, result, media_notes):
    req = e['request']
    cands = []
    for c in result['candidates']:
        if 'ineligible_scope' in c['why']:
            continue  # can never be funded; not worth prompt tokens
        row = {'ad_id': c['ad_id'], 'scope_id': c['scope_id'], 'region': c['region'], 'deliveries': [f['delivery_id'] for f in c['facts']],
               'spend': float(c['spend']), 'outcomes': c['q'], 'outcome_status': c['q_status'],
               'secondary': f'{c["num"]}/{c["den"]}' if c['den'] else c['s_status'], 'meets_limit': c['meets'],
               'draft_allocation': c['allocation_c'] / 100, 'not_fundable_because': c['why']}
        if c['active_limit']:
            row['active_limit'] = {'id': c['active_limit']['limit_id'], 'max_spend': c['active_limit']['max_spend_usd'],
                                   'text': clip(c['active_limit']['reason'], 420)}
        cands.append(row)
    used = {r['ad_id'] for r in cands}
    ads = []
    for a in e['catalog']:
        if a['ad_id'] in used:
            row = {'ad_id': a['ad_id'], 'copy': clip(a['ad_copy'], 260), 'cta': a['cta'],
                   'media_files': [m.split('/')[-1] for m in (a['media_path'] or '').splitlines() if m.strip()][:8]}
            if media_notes.get(a['ad_id']):
                row['media_notes'] = media_notes[a['ad_id']]
            ads.append(row)
    comps, seen = [], set()
    for r in e['comparisons']:
        key = (r['arm_id'], r['changed_element'])
        entry = {'comparison_id': r['comparison_id'], 'arm': r['arm_id'], 'delivery': r['delivery_id']}
        if key not in seen:
            seen.add(key)
            entry.update({'assignment': clip(r['assignment_method'], 300), 'changed': clip(r['changed_element'], 220),
                          'held_fixed': clip(r['held_fixed'], 200)})
        comps.append(entry)
    segs = []
    funded = {c['ad_id'] for c, _ in result['allocations']} or used
    for c in result['candidates']:
        if c['ad_id'] in funded and 'ineligible_scope' not in c['why']:
            for f in c['facts']:
                for s in f['video_segments'][:6]:
                    segs.append({'id': s['segment_report_id'], 'ad_id': c['ad_id'], 'from_s': s['segment_start_ms'] / 1000,
                                 'to_s': s['segment_end_ms'] / 1000, 'start_views': s['playbacks_at_start'],
                                 'end_views': s['playbacks_at_end'], 'cta_clicks': s['cta_clicks']})
    data = {'case_id': req['case_id'], 'request': req['question'], 'objective': req['objective'],
            'success_event': req['success_event'], 'budget': req['budget_usd'],
            'secondary_rule': f'{req["secondary_metric"]} {req["secondary_operator"]} {req["secondary_limit_pct"]}%',
            'cutoff': req['as_of'], 'deadline': req['decision_deadline'], 'candidates': cands, 'ads': ads,
            'draft_unallocated': result['unallocated_c'] / 100}
    if comps:
        data['experiment'] = comps
    if segs:
        data['video_segments'] = segs[:12]
    return data


def norm(s):
    return re.sub(r'[^a-z0-9]+', ' ', (s or '').lower()).strip()


def validate_exclusions(raw, e, result):
    """Keep an exclusion only if its quote really appears in the cited source."""
    ok, dropped = [], []
    req = e['request']
    sources = {req['case_id']: req['question']}
    for l in e['known_ad_limits']:
        if l['effective_on'] <= req['decision_deadline']:
            sources[l['limit_id']] = l['reason'] or ''
    for r in e['comparisons']:
        sources[r['comparison_id']] = sources.get(r['comparison_id'], '') + ' ' + (r['assignment_method'] or '')
    pairs = {(c['scope_id'], c['ad_id']) for c in result['candidates'] if 'ineligible_scope' not in c['why']}
    for x in raw if isinstance(raw, list) else []:
        if not isinstance(x, dict):
            continue
        pair = (x.get('scope_id'), x.get('ad_id'))
        quote = norm(x.get('quote'))
        src = sources.get(x.get('source_id'))
        if pair in pairs and src is not None and len(quote) >= 12 and quote in norm(src) \
                and x.get('category') in ('creative_clearance', 'request_rule', 'pooling_invalid'):
            ok.append({'scope_id': pair[0], 'ad_id': pair[1], 'category': x['category'],
                       'source_id': x['source_id'], 'quote': clip(x.get('quote'), 200)})
        else:
            dropped.append(x)
    # Never let the review remove every fundable candidate of a scope it did not single out with evidence.
    return ok, dropped


def validate_prose(data, e, result):
    req = e['request']
    ads = {c['ad_id'] for c in result['candidates']}
    known = {req['case_id']} | ads | {c['scope_id'] for c in result['candidates']}
    for c in result['candidates']:
        for f in c['facts']:
            known.add(f['delivery_id'])
            known.update(s['segment_report_id'] for s in f['video_segments'])
        known.update(l['limit_id'] for l in c['limits'])
    prose = {}
    text = data.get('rationale')
    if isinstance(text, str) and 40 <= len(text.strip()) <= 900:
        prose['rationale'] = text.strip()
    recs = []
    for r in data.get('creative_recommendations') or []:
        if not isinstance(r, dict) or not r.get('proposed_change') or not r.get('element'):
            continue
        if r.get('ad_variant_id') not in ads:
            continue
        rec = {'ad_variant_id': r['ad_variant_id'], 'element': clip(str(r['element']), 80),
               'proposed_change': clip(str(r['proposed_change']), 300)}
        for k in ('reference', 'reason'):
            if r.get(k):
                rec[k] = clip(str(r[k]), 240)
        if r.get('source_id') in known:
            rec['source_id'] = r['source_id']
        recs.append(rec)
    if recs:
        prose['creative_recommendations'] = recs[:2]
    p = data.get('proposed_comparison')
    if isinstance(p, dict):
        lists = {k: [clip(str(x), 120) for x in p.get(k) or [] if str(x).strip()] for k in ('arms', 'varied', 'held_fixed')}
        if len(lists['arms']) == 2 and len(lists['varied']) == 1 and lists['held_fixed']:
            comp = dict(lists)
            if isinstance(p.get('decision_rule'), str) and len(p['decision_rule']) > 20:
                comp['decision_rule'] = clip(p['decision_rule'], 320)
            prose['proposed_comparison'] = comp
    return prose


# ---- graph nodes -------------------------------------------------------------

def n_retrieve(s):
    e = engine.load_case(s['ctx']['evidence'], s['case_id'])
    return {'evidence': e, 'trace': [{'step': 'retrieve', 'tools': e.get('retrieval_trace', [])[-40:]}]}


def n_policy(s):
    pol = policy_mod.parse_policy(s['evidence'])
    return {'policy': pol, 'trace': s['trace'] + [{'step': 'policy', 'policy': pol}]}


def n_decide(s):
    pol = s['policy']
    result = engine.decide(s['evidence'], pol)
    excl, notes = policy_mod.clearance_exclusions(s['evidence'], pol, result)
    if excl:
        pol = dict(pol, exclude_pairs=list(excl), exclude_reasons=excl, clearance_notes=notes)
        result = engine.decide(s['evidence'], pol)
    return {'result': result, 'policy': pol, 'trace': s['trace'] + [{'step': 'decide', 'clearance': notes, 'allocations': engine.allocation_rows(result),
                                                      'unallocated': result['unallocated_c'] / 100}]}


def n_review(s):
    ctx, e, pol, result = s['ctx'], s['evidence'], s['policy'], s['result']
    trace = list(s['trace'])
    flags = needs_review(e, pol, result)
    client = ctx.get('client')
    scope = ctx.get('llm_scope', 'all')
    if client is None or scope == 'none' or (scope == 'residual' and not flags):
        return {'mode': 'deterministic', 'prose': {}, 'trace': trace + [{'step': 'review', 'skipped': True, 'flags': flags}]}
    case_id = s['case_id']
    try:
        notes = {}
        if flags and ctx.get('vision', True):
            used = {c['ad_id'] for c in result['candidates'] if 'ineligible_scope' not in c['why']}
            for a in e['catalog']:
                if a['ad_id'] in used and a['media_path']:
                    try:
                        d = media.describe(client, ctx['dataset'], a['media_path'], ctx['media_cache'], case_id)
                    except Exception as ex:  # review continues on text evidence alone
                        d = None
                        trace.append({'step': 'vision', 'ad_id': a['ad_id'], 'error': f'{type(ex).__name__}: {str(ex)[:160]}'})
                    if d:
                        notes[a['ad_id']] = d
        payload = compact_input(e, pol, result, notes)
        text, usage = client.chat('text', [{'role': 'system', 'content': SYSTEM},
                                           {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}],
                                  case_id, 'review', max_tokens=800)
        data = llm.parse_json(text)
        excl, dropped = validate_exclusions(data.get('exclusions'), e, result) if flags else ([], data.get('exclusions') or [])
        # A placement stays open to at least one unit: if the model would rule out every
        # fundable unit in a placement, its reading is not trusted there.
        fundable = {}
        for c in result['candidates']:
            if not c['why']:
                fundable.setdefault(c['scope_id'], set()).add(c['ad_id'])
        hit = {}
        for x in excl:
            hit.setdefault(x['scope_id'], set()).add(x['ad_id'])
        wiped = {sid for sid, ads in hit.items() if fundable.get(sid) and fundable[sid] <= ads}
        if wiped:
            dropped = list(dropped) + [dict(x, dropped_because='would rule out every fundable unit in the placement')
                                       for x in excl if x['scope_id'] in wiped]
            excl = [x for x in excl if x['scope_id'] not in wiped]
        trace.append({'step': 'review', 'flags': flags, 'usage': usage, 'accepted_exclusions': excl,
                      'dropped_exclusions': dropped, 'media_notes': bool(notes)})
        if excl:
            why = {'creative_clearance': 'creative_clearance_failed', 'pooling_invalid': 'pooling_not_supported'}
            reasons = dict(pol.get('exclude_reasons', {}))
            reasons.update({f'{x["scope_id"]}/{x["ad_id"]}': why.get(x['category'], 'request_specific_exclusion') for x in excl})
            pol2 = dict(pol, exclude_pairs=list(reasons), exclude_reasons=reasons, review_exclusions=excl)
            result2 = engine.decide(e, pol2)
            # No second model call: the allocation changed, so the rationale is rebuilt
            # by code and only the model's creative advice and test idea are kept.
            data = {k: v for k, v in data.items() if k != 'rationale'}
            trace.append({'step': 'review_applied', 'allocations': engine.allocation_rows(result2)})
            pol, result = pol2, result2
        prose = validate_prose(data, e, result)
        return {'mode': 'model_reviewed', 'prose': prose, 'policy': pol, 'result': result, 'trace': trace}
    except Exception as ex:  # rate limit, bad JSON, network: keep the exact deterministic answer
        trace.append({'step': 'review', 'error': f'{type(ex).__name__}: {str(ex)[:200]}', 'flags': flags})
        return {'mode': 'deterministic_fallback', 'prose': {}, 'trace': trace}


def n_finalize(s):
    row = writer.build_row(s['result'], s['evidence'], s['policy'], s.get('prose'))
    return {'row': row}


def n_verify(s):
    issues = verify_row(s['row'], s['evidence'], s['result'])
    trace = s['trace'] + [{'step': 'verify', 'issues': issues}]
    if issues and s.get('prose'):
        # Model prose broke a check: rebuild from deterministic text only.
        row = writer.build_row(s['result'], s['evidence'], s['policy'], None)
        issues = verify_row(row, s['evidence'], s['result'])
        trace.append({'step': 'verify_retry_without_model_prose', 'issues': issues})
        return {'row': row, 'issues': issues, 'trace': trace, 'mode': 'deterministic_fallback'}
    return {'issues': issues, 'trace': trace}


def verify_row(row, e, result):
    """Hard invariants on the final row. Returns a list of problems."""
    req = e['request']
    issues = []
    allocs = json.loads(row['allocations_json'])
    total = sum(engine.cents(a['allocation_usd']) for a in allocs)
    if total + engine.cents(row['unallocated_budget_usd']) != engine.cents(req['budget_usd']):
        issues.append('allocation plus unallocated does not equal budget')
    cands = {(c['scope_id'], c['ad_id']): c for c in result['candidates']}
    scope_tot = {}
    for a in allocs:
        key = (a['scope']['scope_id'], a['ad_variant_id'])
        c = cands.get(key)
        if c is None:
            issues.append(f'allocation to unknown pair {key}')
            continue
        if c['why']:
            issues.append(f'allocation to ineligible candidate {key}: {c["why"]}')
        if engine.cents(a['allocation_usd']) <= 0:
            issues.append('non-positive allocation')
        if result['policy'].get('mode', 'continuous') == 'continuous' and engine.cents(a['allocation_usd']) > c['cap']:
            issues.append(f'allocation above cap for {key}')
        scope_tot[key[0]] = scope_tot.get(key[0], 0) + engine.cents(a['allocation_usd'])
    for sid, t in scope_tot.items():
        cap = next(c['scope_cap'] for c in result['candidates'] if c['scope_id'] == sid)
        if t > cap:
            issues.append(f'scope cap exceeded in {sid}')
    known = {req['case_id']} | {s['scope_id'] for s in e['scopes']} | {a['ad_id'] for a in e['catalog']}
    for rec in e['deliveries'] + e['comparison_extra_deliveries']:
        known.add(rec['delivery']['delivery_id'])
        known.update(r['report_id'] for r in rec['all_outcomes'])
        known.update(r['report_id'] for r in rec['all_secondary'])
        known.update(v['segment_report_id'] for v in rec['video_segments'])
    known.update(l['limit_id'] for l in e['known_ad_limits'])
    known.update(r['comparison_id'] for r in e['comparisons'])
    for ref in json.loads(row['evidence_refs_json']):
        if ref['source_id'] not in known:
            issues.append(f'evidence ref {ref["source_id"]} not in retrieved evidence')
    for k in writer.COLUMNS:
        if k.endswith('_json') and not isinstance(json.loads(row[k]), list):
            issues.append(f'{k} is not a list')
    if not row['rationale'].strip():
        issues.append('empty rationale')
    return issues


NODES = [('retrieve', n_retrieve), ('policy', n_policy), ('decide', n_decide), ('review', n_review),
         ('finalize', n_finalize), ('verify', n_verify)]


def build_graph():
    if StateGraph is None:
        return None
    g = StateGraph(State)
    for name, fn in NODES:
        g.add_node(name, fn)
    g.set_entry_point('retrieve')
    for (a, _), (b, _) in zip(NODES, NODES[1:]):
        g.add_edge(a, b)
    g.add_edge('verify', END)
    return g.compile()


def run_case(case_id, ctx, graph=None):
    state = {'case_id': case_id, 'ctx': ctx}
    if graph is not None:
        state = graph.invoke(state)
    else:
        for _, fn in NODES:
            state.update(fn(state))
    return state
