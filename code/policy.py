"""Request policy parser.

Turns explicit constraints written in the request text and in signed limit
records into a small validated policy for engine.decide(). Everything here is
pattern-based on the request itself; no case IDs and no sample answers.
"""
import re

MONEY = r'\$(\d+(?:,\d{3})*(?:\.\d+)?)'


def money(s):
    return float(s.replace(',', ''))


def parse_policy(e):
    req = e['request']
    q = req['question']
    p = {'signals': []}
    m = re.search(r'[Rr]equire at least (\d+) confirmed outcomes', q)
    if m:
        p['min_outcomes'] = int(m.group(1)); p['signals'].append('minimum_confirmed_outcomes')
    # Signed per-ad contribution terms stated in the request.
    terms = {}
    for m in re.finditer(MONEY + r' per qualifying \w+ for (ad_\d+)((?:,? and \$[\d.,]+ for ad_\d+|, \$[\d.,]+ for ad_\d+)*)', q):
        terms[m.group(2)] = money(m.group(1))
        for v, a in re.findall(MONEY + r' for (ad_\d+)', m.group(3)):
            terms[a] = money(v)
    # Signed finance terms carried on current limit records.
    for l in e['known_ad_limits']:
        if l['effective_on'] > req['decision_deadline']:
            continue
        reason = l['reason'] or ''
        if re.search(r'not approved for the current booking', reason, re.I):
            continue
        m = re.search(r'[Cc]ontribution is ' + MONEY + r' per qualifying', reason)
        if m:
            terms[l['ad_id']] = money(m.group(1))
    if terms:
        p['contribution_per_outcome'] = terms; p['signals'].append('signed_contribution_terms')
    if re.search(r'at most one complete block|No partial blocks', q):
        p['mode'] = 'one_block'; p['signals'].append('indivisible_block')
    if re.search(r'full-budget alternatives', q):
        p['mode'] = 'reservation'; p['signals'].append('full_budget_reservation')
    m = re.search(r'shared cap covers ((?:ad_\d+(?:, | and |, and )?)+) together', q)
    if m:
        ads = re.findall(r'ad_\d+', m.group(1))
        caps = [(d, money(v)) for d, v in re.findall(r'shared cap published and effective on (\d{4}-\d{2}-\d{2}) (?:was|is) ' + MONEY, q)
                if d <= req['decision_deadline']]
        if caps:
            caps.sort()
            p['shared_caps'] = [{'ads': ads, 'cap_usd': caps[-1][1], 'effective_on': caps[-1][0],
                                 'superseded': caps[:-1]}]
            p['signals'].append('shared_cap')
    if re.search(r'[Rr]equire zero [\w\- ]*misroutes', q):
        p['zero_other_metrics'] = True; p['signals'].append('separate_zero_requirement')
    m = re.search(r'at least ' + MONEY + r' of media per arm(?: plus a one-time ' + MONEY + r' setup fee)?', q) or \
        re.search(MONEY + r' of media (?:for each|per) arm', q) or re.search(MONEY + r'-per-arm', q)
    if m:
        fee = money(m.group(2)) if m.lastindex and m.lastindex >= 2 and m.group(2) else 0.0
        p['test_price'] = {'per_arm_usd': money(m.group(1)), 'setup_fee_usd': fee}
        p['signals'].append('test_price')
    m = re.search(r'Use (delivery_\d+) as the reference extract', q)
    if m:
        p['reference_delivery'] = m.group(1); p['signals'].append('reference_delivery')
    m = re.search(r'Placement approval requires the shipped creative to use (.+?)\.(?:\s|$)', q)
    if m:
        p['creative_requirement'] = m.group(1); p['signals'].append('creative_requirement')
    m = re.search(r'draft creative question is [‘\'"“](.+?)[’\'"”]', q)
    if m:
        p['draft_test_question'] = m.group(1); p['signals'].append('draft_test_question')
    m = re.search(r'follow-up creative test for (ad_\d+) only if the current cohort has a settled count of zero', q)
    if m:
        p['zero_count_test_ad'] = m.group(1); p['signals'].append('conditional_followup_test')
    return p


STOP = set('the a an and or of to for with in on at by from is are be it its this that use uses using copy creative '
           'wording visual message video still ad ads first no not'.split())


def tokens(text):
    return {t for t in re.findall(r'[a-z0-9]+', (text or '').lower().replace('-', ' ')) if t not in STOP and len(t) > 1}


def creative_match(requirement, ad):
    """Share of requirement tokens found in the ad's copy, CTA or asset name."""
    want = tokens(requirement)
    have = tokens(' '.join([ad.get('ad_copy') or '', ad.get('cta') or '',
                            re.sub(r'\d{6,}', ' ', (ad.get('media_path') or '').replace('/', ' ').replace('.', ' '))]))
    have |= {t[:-1] for t in have if t.endswith('s')}
    hit = {t for t in want if t in have or (t.endswith('s') and t[:-1] in have)}
    score = len(hit) / len(want) if want else 0.0
    cta = (ad.get('cta') or '').strip().lower()
    if cta and cta in (requirement or '').lower():
        score += 0.5  # the note names this ad's button label
    return score


CROSS = 'Cross-check this unit against the same placement sign-off.'
OVERLAP = re.compile(r'repeat (shoppers|subjects|users|households)|no cross-list|overlap|appear more than once|'
                     r'not (been )?(signed off|deduplicated)|duplicate', re.I)


def unique_best(scores, margin=0.2, floor=0.3):
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    if len(ranked) > 1 and ranked[0][1] >= floor and ranked[0][1] - ranked[1][1] >= margin:
        return ranked[0][0]
    return None


def clearance_exclusions(e, pol, result):
    """Deterministic creative-clearance and pooling checks.

    Returns ({'scope/ad': why_code}, notes). Only fires when the evidence
    separates the candidates; ties are left for the model/vision review.
    """
    ads = {a['ad_id']: a for a in e['catalog']}
    out, notes = {}, []
    by_scope = {}
    for c in result['candidates']:
        if 'ineligible_scope' not in c['why']:
            by_scope.setdefault(c['scope_id'], []).append(c)
    for sid, cs in by_scope.items():
        if len(cs) < 2:
            continue
        req_text = pol.get('creative_requirement')
        if req_text:
            best = unique_best({c['ad_id']: creative_match(req_text, ads[c['ad_id']]) for c in cs})
            if best:
                for c in cs:
                    if c['ad_id'] != best:
                        out[f'{sid}/{c["ad_id"]}'] = 'creative_clearance_failed'
                notes.append({'scope_id': sid, 'rule': 'request_creative_requirement', 'kept': best, 'basis': 'copy/CTA/asset-name match'})
            continue
        direct = [c for c in cs if c['active_limit'] and CROSS not in (c['active_limit']['reason'] or '')]
        cross = [c for c in cs if c['active_limit'] and CROSS in (c['active_limit']['reason'] or '')]
        if len(direct) == 1 and cross:
            text = direct[0]['active_limit']['reason']
            best = unique_best({c['ad_id']: creative_match(text, ads[c['ad_id']]) for c in direct + cross}, margin=0.1, floor=0.2)
            basis = 'copy/CTA/asset-name match'
            if best is None:
                # The sign-off was issued for one unit and only cross-referenced on the other.
                best, basis = direct[0]['ad_id'], 'sign-off issued for this unit; text match inconclusive'
            for c in direct + cross:
                if c['ad_id'] != best:
                    out[f'{sid}/{c["ad_id"]}'] = 'creative_clearance_failed'
            notes.append({'scope_id': sid, 'rule': 'signed_placement_note', 'kept': best, 'basis': basis,
                          'source_id': direct[0]['active_limit']['limit_id']})
    # Arms that span several deliveries may only be pooled when the audit supports it.
    method = {r['delivery_id']: r['assignment_method'] or '' for r in e['comparisons']}
    for c in result['candidates']:
        ids = [f['delivery_id'] for f in c['facts']]
        if len(ids) > 1 and any(OVERLAP.search(method.get(i, '')) for i in ids):
            out[f'{c["scope_id"]}/{c["ad_id"]}'] = 'pooling_not_supported'
            notes.append({'scope_id': c['scope_id'], 'rule': 'pooling_not_supported', 'ad_id': c['ad_id']})
    return out, notes
