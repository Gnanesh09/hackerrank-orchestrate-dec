#!/usr/bin/env python3
"""AdOracle entry point.

  python3 code/main.py                 # all requests -> output.csv (resumes)
  python3 code/main.py --samples       # the 37 worked samples + field regression
  python3 code/main.py --case case_01  # one or more cases (comma separated)

Each finished case is checkpointed under code/runs/current/cases/, so an
interrupted or rate-limited run continues where it stopped. Without a Groq key
(or with --llm none) the run is fully deterministic and still complete.
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import llm  # noqa: E402
import pipeline  # noqa: E402
import writer  # noqa: E402
from evidence import Evidence  # noqa: E402

CODE_FILES = ['engine.py', 'policy.py', 'writer.py', 'pipeline.py', 'evidence.py', 'media.py']


def code_version():
    h = hashlib.sha256()
    for name in CODE_FILES:
        h.update((HERE / name).read_bytes())
    return h.hexdigest()[:12]


def read_requests(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return [r['case_id'] for r in csv.DictReader(f)]


def write_csv(path, rows):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=writer.COLUMNS)
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument('--case', help='comma separated case IDs')
    g.add_argument('--samples', action='store_true')
    g.add_argument('--all', action='store_true')
    p.add_argument('--dataset', type=Path, default=ROOT / 'dataset')
    p.add_argument('--run-dir', type=Path, default=HERE / 'runs' / 'current')
    p.add_argument('--output', type=Path)
    p.add_argument('--llm', choices=['all', 'residual', 'none'], default=os.environ.get('ADORACLE_LLM', 'residual'),
                   help='all: model review + prose for every case; residual: only cases whose signed text can change '
                        'eligibility; none: deterministic only')
    p.add_argument('--no-vision', action='store_true')
    p.add_argument('--fresh', action='store_true', help='ignore checkpoints')
    p.add_argument('--upgrade', action='store_true', help='re-run cases that previously fell back to deterministic text')
    a = p.parse_args()

    llm.load_dotenv(ROOT / '.env')
    run = a.run_dir
    (run / 'cases').mkdir(parents=True, exist_ok=True)
    if a.case:
        ids, default_out = a.case.split(','), run / 'case_output.csv'
    elif a.samples:
        ids, default_out = read_requests(a.dataset / 'sample_marketing_requests.csv'), run / 'sample_output.csv'
    else:
        ids, default_out = read_requests(a.dataset / 'marketing_requests.csv'), ROOT / 'output.csv'
    out = a.output or default_out

    use_llm = a.llm != 'none' and llm.available()
    if a.llm != 'none' and not use_llm:
        print('No GROQ_API_KEY found: running the deterministic pipeline only.', file=sys.stderr)
    client = llm.Groq(run / 'llm_cache', run / 'usage.jsonl') if use_llm else None
    ctx = {'evidence': Evidence(a.dataset), 'dataset': a.dataset, 'client': client, 'llm_scope': a.llm if use_llm else 'none',
           'vision': not a.no_vision, 'media_cache': run / 'media_cache'}
    version = code_version()
    graph = pipeline.build_graph()
    rows, stats = [], {'reused': 0, 'ran': 0, 'failed': 0}
    started = time.time()
    for i, cid in enumerate(ids, 1):
        ck = run / 'cases' / f'{cid}.json'
        saved = json.loads(ck.read_text()) if ck.exists() and not a.fresh else None
        reuse = saved and saved['code_version'] == version and not saved.get('issues')
        if reuse and use_llm and saved['mode'] in ('deterministic', 'deterministic_fallback'):
            # A key is available now: retry cases that only have deterministic text, unless the scope excludes them.
            reuse = not (a.upgrade or saved['llm_scope'] != a.llm)
        if reuse:
            rows.append(saved['row'])
            stats['reused'] += 1
            continue
        try:
            ctx['evidence'].trace.clear()
            s = pipeline.run_case(cid, ctx, graph)
            record = {'case_id': cid, 'code_version': version, 'mode': s.get('mode', 'deterministic'),
                      'llm_scope': ctx['llm_scope'], 'issues': s.get('issues', []), 'row': s['row'], 'trace': s['trace'],
                      'models': {r: llm.model_for(r) for r in ('text', 'vision')} if use_llm else {}}
            ck.write_text(json.dumps(record, ensure_ascii=False, default=str))
            rows.append(s['row'])
            stats['ran'] += 1
            if s.get('issues'):
                print(f'{cid}: verify issues {s["issues"]}', file=sys.stderr)
        except Exception as ex:
            stats['failed'] += 1
            print(f'{cid}: FAILED {type(ex).__name__}: {ex}', file=sys.stderr)
        if i % 25 == 0 or i == len(ids):
            write_csv(out, rows)
            print(f'[{i}/{len(ids)}] {stats} {time.time() - started:.0f}s', file=sys.stderr)
    write_csv(out, rows)
    modes = {}
    for cid in ids:
        ck = run / 'cases' / f'{cid}.json'
        if ck.exists():
            m = json.loads(ck.read_text())['mode']
            modes[m] = modes.get(m, 0) + 1
    manifest = {'finished_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'code_version': version, 'cases': len(ids),
                'rows_written': len(rows), 'stats': stats, 'modes': modes, 'llm_scope': ctx['llm_scope'],
                'models': {r: llm.model_for(r) for r in ('text', 'vision', 'eval')} if use_llm else {},
                'output': str(out), 'langgraph': graph is not None}
    (run / f'manifest_{"samples" if a.samples else "cases" if a.case else "all"}.json').write_text(json.dumps(manifest, indent=1))
    print(json.dumps(manifest))
    return 1 if stats['failed'] else 0


if __name__ == '__main__':
    sys.exit(main())
