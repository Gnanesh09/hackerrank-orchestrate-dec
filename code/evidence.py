"""Read-only, cutoff-aware evidence tools for the Orchestrate dataset.

Copy to code/evidence.py. Run from repository root:
    python -X utf8 code/evidence.py --case case_01 > case_01_evidence.json
    python -X utf8 code/evidence.py --audit > evidence_audit.json

No model or API key required. This is the retrieval layer, not the final agent.
"""
import argparse
import csv
import json
import operator
import re
import sqlite3
from collections import Counter
from pathlib import Path

DATABASES = (
    'ab_tests', 'ad_limits', 'ads', 'case_scopes', 'delivery_report',
    'outcome_reports', 'secondary_reports', 'video_segment_metrics',
)
OPS = {'<=': operator.le, '>=': operator.ge, '<': operator.lt,
       '>': operator.gt, '=': operator.eq, '==': operator.eq}


def latest(rows, keys):
    """Return latest visible snapshot per logical key, not a sum of snapshots."""
    chosen = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        if key not in chosen or row['reported_on'] > chosen[key]['reported_on']:
            chosen[key] = row
    return list(chosen.values())


def report_status(row, value_key):
    if row is None:
        return 'unavailable'
    if row[value_key] is None:
        return 'pending' if row.get('settles_on') else 'unavailable'
    return 'confirmed'


def delivery_metrics(request, delivery, outcomes, secondary):
    """Exact metric matching only. Preserve raw counts and source IDs.

    Net value is computed only when request CSV provides the unit contribution;
    signed per-ad terms written in the question must be resolved downstream.
    The window metadata is preserved for further maturity/comparability review.
    """
    out = next((r for r in outcomes if r['stage'] == 'outcome'
                and r['event'] == request['success_event']), None)
    sec = next((r for r in secondary if r['metric'] == request['secondary_metric']), None)
    spend = delivery['spend_usd']
    count = out['count'] if out else None
    p_status = report_status(out, 'count')
    cpo = spend / count if count is not None and count > 0 else None
    obj = request['objective']
    value, unit = None, 'USD'
    if obj == 'cost_per_outcome':
        value = cpo
    elif obj == 'max_confirmed_outcomes':
        value, unit = count, 'count'
    elif obj == 'net_value':
        raw_value = request.get('outcome_value_usd')
        if raw_value not in (None, '') and count is not None:
            value = count * (float(raw_value) - float(request.get('incentive_cost_usd') or 0)) - spend
    if value is None and p_status == 'confirmed':
        p_status = 'unavailable'
    s_status = report_status(sec, 'numerator')
    num = sec['numerator'] if sec else None
    den = sec['denominator'] if sec else None
    rate = 100 * num / den if num is not None and den is not None and den > 0 else None
    if rate is None and s_status == 'confirmed':
        s_status = 'unavailable'
    op = request['secondary_operator']
    limit = float(request['secondary_limit_pct'])
    # Compare without rounding the displayed percentage first.
    meets = OPS[op](num * 100, limit * den) if rate is not None else None
    return {
        'spend_usd': spend, 'qualifying_outcomes': count,
        'cost_per_outcome_usd': cpo,
        'outcomes_per_usd': count / spend if count is not None and spend > 0 else None,
        'primary': {'name': obj, 'value': value, 'unit': unit, 'status': p_status,
                    'source_id': out['report_id'] if out else None},
        'secondary': {'name': request['secondary_metric'], 'value': rate,
                      'unit': 'percent', 'status': s_status, 'operator': op,
                      'limit': limit, 'meets_limit': meets, 'numerator': num,
                      'denominator': den, 'window_days': sec['window_days'] if sec else None,
                      'settles_on': sec['settles_on'] if sec else None,
                      'source_id': sec['report_id'] if sec else None},
    }


class Evidence:
    def __init__(self, dataset):
        self.dataset = Path(dataset).resolve()
        self.db = sqlite3.connect(':memory:', uri=True)
        self.db.row_factory = sqlite3.Row
        for name in DATABASES:
            path = self.dataset / (name + '.sqlite')
            if not path.is_file():
                raise FileNotFoundError(path)
            self.db.execute(f'ATTACH DATABASE ? AS "{name}"', (path.as_uri() + '?mode=ro',))
        self.db.execute('PRAGMA query_only=ON')
        self.requests = {}
        for file in ('sample_marketing_requests.csv', 'marketing_requests.csv'):
            with (self.dataset / file).open(encoding='utf-8-sig', newline='') as f:
                for row in csv.DictReader(f):
                    if row['case_id'] in self.requests:
                        raise ValueError('Duplicate case ID: ' + row['case_id'])
                    self.requests[row['case_id']] = row
        self.briefs = {}
        for path in sorted((self.dataset / 'campaign_briefs').glob('*.md')):
            body = path.read_text(encoding='utf-8-sig')
            match = re.search(r'\bcampaign_\d+\b', body)
            if match:
                self.briefs[match.group()] = {'source_id': match.group(),
                    'path': str(path.relative_to(self.dataset)), 'text': body}
        self.trace = []

    def close(self):
        self.db.close()

    def query(self, tool, sql, params=()):
        rows = [dict(r) for r in self.db.execute(sql, params)]
        self.trace.append({'tool': tool, 'query': sql.strip(), 'params': list(params),
                           'row_count': len(rows), 'source_ids': sorted({
                               str(r[k]) for r in rows for k in ('report_id', 'delivery_id',
                               'limit_id', 'segment_report_id', 'comparison_id', 'scope_id', 'ad_id')
                               if r.get(k) is not None})})
        return rows

    def get_campaign_brief(self, case_id):
        req = self.requests[case_id]
        brief = self.briefs.get(req['campaign_id'])
        self.trace.append({'tool': 'get_campaign_brief', 'case_id': case_id,
                           'source_ids': [brief['source_id']] if brief else []})
        return brief

    def get_case_scopes(self, case_id):
        return self.query('get_case_scopes', 'SELECT * FROM case_scopes.case_scopes WHERE case_id=? ORDER BY scope_id', (case_id,))

    def get_ad_catalog(self, case_id):
        return self.query('get_ad_catalog', 'SELECT * FROM ads.ads WHERE campaign_id=? ORDER BY ad_id', (self.requests[case_id]['campaign_id'],))

    def get_delivery(self, case_id, delivery_id):
        """Explicit historical/peer lookup. Outside-case deliveries are never fundable."""
        req = self.requests[case_id]
        rows = self.query('get_delivery', '''SELECT d.*, a.campaign_id, a.ad_source, s.case_id AS delivery_case_id
            FROM delivery_report.delivery_report d JOIN ads.ads a USING(ad_id)
            JOIN case_scopes.case_scopes s USING(scope_id)
            WHERE d.delivery_id=? AND d.delivery_date<=? AND a.campaign_id=?''',
            (delivery_id, req['as_of'], req['campaign_id']))
        if not rows:
            return None
        result = self.enrich(req, rows[0])
        result['outside_case'] = rows[0]['delivery_case_id'] != case_id
        result['scope'] = self.query('get_delivery_scope', 'SELECT * FROM case_scopes.case_scopes WHERE scope_id=?', (rows[0]['scope_id'],))[0]
        return result

    def enrich(self, req, delivery):
        did, cutoff = delivery['delivery_id'], req['as_of']
        outcomes = self.query('get_outcome_reports', '''SELECT * FROM outcome_reports.outcome_reports
            WHERE delivery_id=? AND reported_on<=? ORDER BY reported_on, report_id''', (did, cutoff))
        secondary = self.query('get_secondary_reports', '''SELECT * FROM secondary_reports.secondary_reports
            WHERE delivery_id=? AND reported_on<=? ORDER BY reported_on, report_id''', (did, cutoff))
        video = self.query('get_video_segments', '''SELECT * FROM video_segment_metrics.video_segment_metrics
            WHERE delivery_id=? AND reported_on<=? ORDER BY segment_start_ms, reported_on''', (did, cutoff))
        o = latest(outcomes, ('delivery_id', 'event'))
        s = latest(secondary, ('delivery_id', 'metric'))
        v = latest(video, ('delivery_id', 'segment_start_ms', 'segment_end_ms'))
        for segment in v:
            n = segment['playbacks_at_start']
            clicks = segment['cta_clicks']
            segment['cta_clicks_per_100_playbacks'] = 100 * clicks / n if n and clicks is not None else None
            segment['retention_pct'] = 100 * segment['playbacks_at_end'] / n if n else None
        return {'delivery': delivery, 'outcomes': o, 'secondary_reports': s,
                'video_segments': v, 'metrics': delivery_metrics(req, delivery, o, s)}

    def get_case_evidence(self, case_id):
        self.trace = []
        req = self.requests[case_id]
        cutoff = req['as_of']
        brief = self.get_campaign_brief(case_id)
        scopes = self.get_case_scopes(case_id)
        catalog = self.get_ad_catalog(case_id)
        deliveries = self.query('query_performance', '''SELECT d.*, a.ad_source, a.campaign_id
            FROM delivery_report.delivery_report d JOIN case_scopes.case_scopes s USING(scope_id)
            JOIN ads.ads a USING(ad_id)
            WHERE s.case_id=? AND a.campaign_id=? AND d.delivery_date<=? ORDER BY d.scope_id,d.ad_id,d.delivery_id''',
            (case_id, req['campaign_id'], cutoff))
        limits = self.query('get_ad_limits', '''SELECT l.* FROM ad_limits.ad_limits l
            JOIN case_scopes.case_scopes s USING(scope_id) WHERE s.case_id=? AND l.reported_on<=?
            ORDER BY l.scope_id,l.ad_id,l.effective_on,l.reported_on''', (case_id, cutoff))
        # Keep all known signed records; the optimizer must resolve supersession,
        # simultaneous restrictions and future-effective terms against booking time.
        comparisons = self.query('get_ab_comparisons', '''SELECT t.* FROM ab_tests.ab_tests t
            WHERE t.reported_on<=? AND t.comparison_id IN (
                SELECT x.comparison_id FROM ab_tests.ab_tests x
                JOIN delivery_report.delivery_report d USING(delivery_id)
                JOIN case_scopes.case_scopes s USING(scope_id)
                JOIN ads.ads a USING(ad_id)
                WHERE s.case_id=? AND a.campaign_id=? AND x.reported_on<=? AND d.delivery_date<=?)
            ORDER BY t.comparison_id,t.arm_id,t.delivery_id''',
            (cutoff, case_id, req['campaign_id'], cutoff, cutoff))
        enriched = [self.enrich(req, d) for d in deliveries]
        # Retrieve all visible assigned arms, including outside-case deliveries when applicable.
        known = {d['delivery']['delivery_id'] for d in enriched}
        extra = []
        for did in sorted({a['delivery_id'] for a in comparisons} - known):
            record = self.get_delivery(case_id, did)
            if record:
                extra.append(record)
        return {'request': req, 'brief': brief, 'scopes': scopes, 'catalog': catalog,
                'deliveries': enriched, 'known_ad_limits': limits,
                'comparisons': comparisons, 'comparison_extra_deliveries': extra,
                'retrieval_trace': self.trace.copy()}

    def audit(self):
        counts = Counter()
        examples = {'missing_brief': [], 'no_delivery': [], 'missing_exact_outcome': [],
                    'missing_exact_secondary': [], 'multiple_deliveries_per_pair': []}
        for cid, req in self.requests.items():
            e = self.get_case_evidence(cid)
            counts['requests'] += 1
            counts['delivery_records'] += len(e['deliveries'])
            if not e['brief']:
                examples['missing_brief'].append(cid)
            if not e['deliveries']:
                examples['no_delivery'].append(cid)
            pairs = Counter()
            for d in e['deliveries']:
                delivery, m = d['delivery'], d['metrics']
                pairs[(delivery['scope_id'], delivery['ad_id'])] += 1
                for key in ('primary', 'secondary'):
                    counts[key + '_' + m[key]['status']] += 1
                if not m['primary']['source_id']:
                    examples['missing_exact_outcome'].append([cid, delivery['delivery_id']])
                if not m['secondary']['source_id']:
                    examples['missing_exact_secondary'].append([cid, delivery['delivery_id']])
            examples['multiple_deliveries_per_pair'].extend([cid, *pair, n] for pair, n in pairs.items() if n > 1)
        return {'counts': dict(counts), 'diagnostics': {k: {'count': len(v), 'examples': v[:25]} for k,v in examples.items()}}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--dataset', type=Path, default=Path(__file__).resolve().parents[1] / 'dataset')
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--case')
    g.add_argument('--audit', action='store_true')
    args = p.parse_args()
    e = Evidence(args.dataset)
    try:
        result = e.audit() if args.audit else e.get_case_evidence(args.case)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    finally:
        e.close()


if __name__ == '__main__':
    main()
