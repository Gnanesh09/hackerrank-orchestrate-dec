#!/usr/bin/env python3
"""AdOracle evaluator.

  python3 code/evaluation/main.py            # score the sample run + audit the full run

1. Sample regression: every output field of the 37 worked samples is compared
   with dataset/sample_output.csv (used here only, never at inference).
2. Full-run audit: hard invariants on every row of output.csv, re-derived from
   the databases, plus the agent trace of each case.
3. Optional judge model (GROQ_EVAL_MODEL, independent of the agent models)
   reads rationale / recommendations against the evidence table and flags
   unsupported claims. Skipped without a key.

Writes code/evaluation/evaluation.md and code/evaluation/usage_report.md.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
ROOT = CODE.parent
sys.path.insert(0, str(CODE))

import engine  # noqa: E402
import llm  # noqa: E402
import pipeline  # noqa: E402
import policy as policy_mod  # noqa: E402
from evidence import Evidence  # noqa: E402

JUDGE = ('You audit one media-budget recommendation. The evidence table is exact. Check only the prose: does the '
         'rationale agree with the allocation and the table, does every number in it appear in or follow from the table, '
         'do creative recommendations and the proposed test refer to real ads and change one thing? Reply JSON: '
         '{"verdict":"pass|warn|fail","unsupported_claims":[""],"note":""}')


def load(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        return {r['case_id']: r for r in csv.DictReader(f)}


def close(a, b, tol=0.011):
    if a is None or b is None:
        return a is None and b is None
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return a == b


def compare_sample(got, exp):
    """Field-by-field comparison. Returns {field: (ok, detail)}."""
    res = {}
    ga = {(a['scope']['scope_id'], a['ad_variant_id']): engine.cents(a['allocation_usd']) for a in json.loads(got['allocations_json'])}
    ea = {(a['scope']['scope_id'], a['ad_variant_id']): engine.cents(a['allocation_usd']) for a in json.loads(exp['allocations_json'])}
    res['allocations'] = (ga == ea, '' if ga == ea else f'expected {ea} got {ga}')
    ok = engine.cents(got['unallocated_budget_usd']) == engine.cents(exp['unallocated_budget_usd'])
    res['unallocated'] = (ok, '' if ok else f'expected {exp["unallocated_budget_usd"]} got {got["unallocated_budget_usd"]}')
    gm = {(m['scope']['scope_id'], m['ad_variant_id']): m for m in json.loads(got['decision_metrics_json'])}
    em = {(m['scope']['scope_id'], m['ad_variant_id']): m for m in json.loads(exp['decision_metrics_json'])}
    diffs = []
    for key, m in em.items():
        g = gm.get(key)
        if g is None:
            diffs.append(f'missing {key}')
            continue
        for part in ('primary', 'secondary'):
            for field in ('name', 'value', 'status', 'unit') + (('operator', 'limit', 'meets_limit') if part == 'secondary' else ()):
                if field in m[part] and not close(g[part].get(field), m[part][field]):
                    diffs.append(f'{key[1]}@{key[0]} {part}.{field}: expected {m[part][field]} got {g[part].get(field)}')
        for field in ('spend_usd', 'qualifying_outcomes'):
            if field in m and not close(g.get(field), m[field]):
                diffs.append(f'{key[1]}@{key[0]} {field}: expected {m[field]} got {g.get(field)}')
    extra = sorted(set(gm) - set(em))
    res['decision_metrics'] = (not diffs, '; '.join(diffs[:4]))
    res['decision_metrics_extra_rows'] = (not extra, f'{len(extra)} rows not in sample' if extra else '')
    gr = {r['source_id'] for r in json.loads(got['evidence_refs_json'])}
    er = {r['source_id'] for r in json.loads(exp['evidence_refs_json'])}
    recall = len(gr & er) / len(er) if er else 1.0
    precision = len(gr & er) / len(gr) if gr else 1.0
    res['evidence_refs_recall'] = (recall >= 0.999, f'{recall:.2f}' + (f' missing {sorted(er - gr)[:4]}' if er - gr else ''))
    res['evidence_refs_precision'] = (precision >= 0.6, f'{precision:.2f}')
    gc, ec = json.loads(got['comparisons_json']), json.loads(exp['comparisons_json'])
    ids = lambda rows, st: sorted(str(c.get('comparison_id')) for c in rows if c.get('status') == st)
    ok = ids(gc, 'analyzed') == ids(ec, 'analyzed')
    res['comparisons_analyzed'] = (ok, '' if ok else f'expected {ids(ec, "analyzed")} got {ids(gc, "analyzed")}')
    ok = len(ids(gc, 'proposed')) == len(ids(ec, 'proposed'))
    res['comparisons_proposed'] = (ok, '' if ok else f'expected {len(ids(ec, "proposed"))} got {len(ids(gc, "proposed"))}')
    ep = [c for c in ec if c.get('status') == 'proposed' and 'fits_budget' in c]
    gp = [c for c in gc if c.get('status') == 'proposed']
    if ep:
        ok = bool(gp) and all(close(gp[0].get(k), ep[0][k]) for k in ('estimated_cost_usd', 'available_for_test_usd', 'fits_budget'))
        res['test_budget_fields'] = (ok, '' if ok else f'expected {[ep[0][k] for k in ("estimated_cost_usd", "available_for_test_usd", "fits_budget")]}')
    gcr = sorted(str(c.get('ad_variant_id')) for c in json.loads(got['creative_recommendations_json']))
    ecr = sorted(str(c.get('ad_variant_id')) for c in json.loads(exp['creative_recommendations_json']))
    res['creative_recommendation_ads'] = (gcr == ecr, '' if gcr == ecr else f'expected {ecr} got {gcr}')
    res['rationale_present'] = (bool(got['rationale'].strip()), '')
    return res


def judge(client, row, e, result):
    table = [{'ad': c['ad_id'], 'scope': c['scope_id'], 'region': c['region'], 'spend': float(c['spend']), 'outcomes': c['q'],
              'secondary': f'{c["num"]}/{c["den"]}' if c['den'] else c['s_status'], 'meets': c['meets'],
              'allocation': c['allocation_c'] / 100, 'blocked_by': c['why']} for c in result['candidates']]
    payload = {'request': e['request']['question'], 'budget': e['request']['budget_usd'], 'evidence_table': table,
               'unallocated': row['unallocated_budget_usd'], 'rationale': row['rationale'],
               'creative_recommendations': json.loads(row['creative_recommendations_json']),
               'comparisons': json.loads(row['comparisons_json'])}
    text, _ = client.chat('eval', [{'role': 'system', 'content': JUDGE},
                                   {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}],
                          row['case_id'], 'judge', max_tokens=300)
    return llm.parse_json(text)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--dataset', type=Path, default=ROOT / 'dataset')
    p.add_argument('--run-dir', type=Path, default=CODE / 'runs' / 'current')
    p.add_argument('--output', type=Path, default=ROOT / 'output.csv')
    p.add_argument('--samples-output', type=Path)
    p.add_argument('--no-judge', action='store_true')
    p.add_argument('--judge-limit', type=int, default=0, help='0 = judge every row of the full run')
    a = p.parse_args()
    llm.load_dotenv(ROOT / '.env')
    run = a.run_dir
    E = Evidence(a.dataset)
    client = llm.Groq(run / 'llm_cache', run / 'usage.jsonl') if (llm.available() and not a.no_judge) else None
    lines = ['# AdOracle evaluation', '']

    # 1. sample regression
    expected = load(a.dataset / 'sample_output.csv')
    sample_path = a.samples_output or run / 'sample_output.csv'
    fields, sample_lines, full_pass = {}, [], 0
    if sample_path.exists():
        got = load(sample_path)
        for cid, exp in expected.items():
            if cid not in got:
                sample_lines.append(f'| {cid} | MISSING | not produced |')
                continue
            res = compare_sample(got[cid], exp)
            for k, (ok, _) in res.items():
                f = fields.setdefault(k, [0, 0])
                f[0] += ok
                f[1] += 1
            bad = [f'{k}: {d}' if d else k for k, (ok, d) in res.items() if not ok]
            full_pass += not bad
            sample_lines.append(f'| {cid} | {"PASS" if not bad else "DIFF"} | {"<br>".join(b.replace("|", "/") for b in bad)[:900]} |')
        lines += ['## 1. Sample regression (37 worked samples, every field)', '',
                  f'Source: `{sample_path.relative_to(ROOT) if sample_path.is_relative_to(ROOT) else sample_path}`. '
                  f'Cases with every checked field matching: **{full_pass}/{len(expected)}**.', '',
                  '| Field check | Matching cases |', '|---|---|']
        lines += [f'| {k} | {v[0]}/{v[1]} |' for k, v in fields.items()]
        lines += ['', 'Prose fields are compared structurally (which ads, which comparison IDs, budget fields), not word for word.', '',
                  '| Case | Verdict | Differences |', '|---|---|---|'] + sample_lines + ['']
    else:
        lines += ['## 1. Sample regression', '', f'No sample run found at {sample_path}. Run `python3 code/main.py --samples`.', '']

    # 2. full-run audit
    verdicts, counts, judged = [], {'pass': 0, 'warn': 0, 'fail': 0}, 0
    if a.output.exists():
        rows = load(a.output)
        requests = load(a.dataset / 'marketing_requests.csv')
        for cid in requests:
            row = rows.get(cid)
            if row is None:
                verdicts.append((cid, 'fail', 'no row in output.csv', '-'))
                counts['fail'] += 1
                continue
            ck = run / 'cases' / f'{cid}.json'
            saved = json.loads(ck.read_text()) if ck.exists() else {}
            e = engine.load_case(E, cid)
            pol = policy_mod.parse_policy(e)
            result = engine.decide(e, pol)
            det, _ = policy_mod.clearance_exclusions(e, pol, result)
            excl = [x for s in saved.get('trace', []) for x in s.get('accepted_exclusions', [])]
            pairs = dict(det)
            pairs.update({f'{x["scope_id"]}/{x["ad_id"]}': 'request_specific_exclusion' for x in excl})
            if pairs:
                pol = dict(pol, exclude_pairs=list(pairs), exclude_reasons=pairs)
                result = engine.decide(e, pol)
            issues = pipeline.verify_row(row, e, result)
            # The row must equal what the engine derives again from the databases.
            want = {(c['scope_id'], c['ad_id']): amt for c, amt in result['allocations']}
            have = {(x['scope']['scope_id'], x['ad_variant_id']): engine.cents(x['allocation_usd']) for x in json.loads(row['allocations_json'])}
            if want != have:
                issues.append('allocation differs from independent recomputation')
            notes = []
            if excl:
                notes.append('model exclusion accepted: ' + '; '.join(f'{x["ad_id"]} ({x["category"]}, quoted {x["source_id"]})' for x in excl))
            flags = pipeline.needs_review(e, pol, result)
            mode = saved.get('mode', 'unknown')
            verdict = 'fail' if issues else 'pass'
            if not issues and flags and mode != 'model_reviewed':
                verdict = 'warn'
                notes.append('signed text may affect eligibility and no model review ran: ' + ', '.join(flags))
            if client and verdict != 'fail' and (not a.judge_limit or judged < a.judge_limit):
                try:
                    j = judge(client, row, e, result)
                    judged += 1
                    if j.get('verdict') in ('warn', 'fail'):
                        verdict = 'warn' if verdict == 'pass' else verdict
                        notes.append(f'judge {j.get("verdict")}: ' + '; '.join(map(str, (j.get('unsupported_claims') or [j.get('note', '')])[:2])))
                except Exception as ex:
                    notes.append(f'judge skipped ({type(ex).__name__})')
            counts[verdict] += 1
            verdicts.append((cid, verdict, '; '.join(issues + notes), mode))
        lines += ['## 2. Full run: one verdict per scored case', '',
                  f'`{a.output.name}`: {len(rows)} rows. pass {counts["pass"]}, warn {counts["warn"]}, fail {counts["fail"]}. '
                  f'Judge model verdicts: {judged} ({llm.model_for("eval") if client else "not run, no key"}).', '',
                  '- **pass**: budget identity, caps, eligibility, evidence IDs and JSON shape hold, and the allocation equals an independent recomputation.',
                  '- **warn**: invariants hold, but a signed note or multi-delivery arm could change eligibility and was not model-reviewed, or the judge flagged prose.',
                  '- **fail**: an invariant is broken.', '',
                  '| Case | Verdict | Mode | Notes |', '|---|---|---|---|']
        lines += [f'| {c} | {v} | {m} | {n.replace("|", "/")[:400]} |' for c, v, n, m in verdicts]
    else:
        lines += ['## 2. Full run', '', 'No output.csv found. Run `python3 code/main.py`.']
    (HERE / 'evaluation.md').write_text('\n'.join(lines) + '\n')

    # usage report
    agg, raw = llm.summarize_usage(run / 'usage.jsonl')
    u = ['# Usage report', '', f'Source: `code/runs/current/usage.jsonl` ({len(raw)} logged requests).', '']
    if agg:
        u += ['| Role | Model | Calls | Cache hits | Errors | Prompt tokens | Completion tokens | Retries | Avg latency (s) | Est. cost (USD) |',
              '|---|---|---|---|---|---|---|---|---|---|']
        tp = tc = 0
        cost = 0.0
        for (role, model), x in sorted(agg.items(), key=str):
            tp += x['prompt_tokens']
            tc += x['completion_tokens']
            cost += x['est_cost_usd'] or 0
            u.append(f'| {role} | {model} | {x["calls"]} | {x["cached"]} | {x["errors"]} | {x["prompt_tokens"]:,} | {x["completion_tokens"]:,} | '
                     f'{x["retries"]} | {x["latency_s"] / x["calls"] if x["calls"] else 0:.2f} | {x["est_cost_usd"] if x["est_cost_usd"] is not None else "n/a"} |')
        u += ['', f'Total: {tp:,} prompt + {tc:,} completion tokens. Estimated cost ${cost:.4f} at the list prices in `code/llm.py` '
                  '(an estimate; free-tier usage is billed at $0).']
    else:
        u += ['No model calls were made in this run: the pipeline ran in deterministic mode (no `GROQ_API_KEY` configured). '
              'Tokens: 0. Cost: $0.']
    (HERE / 'usage_report.md').write_text('\n'.join(u) + '\n')
    print(json.dumps({'sample_full_match': full_pass, 'sample_fields': fields, 'full_run': counts, 'judged': judged}))


if __name__ == '__main__':
    main()
