#!/usr/bin/env python3
"""Stage and build code.zip (code, prompts, config template, traces, both reports)."""
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
stage = ROOT / 'submission-stage'
shutil.rmtree(stage, ignore_errors=True)
stage.mkdir()
for f in sorted((ROOT / 'code').glob('*')):
    if f.is_file() and f.suffix in ('.py', '.md', '.txt'):
        shutil.copy(f, stage / f.name)
shutil.copy(ROOT / '.env.example', stage / '.env.example')
shutil.copytree(ROOT / 'code' / 'evaluation', stage / 'evaluation', ignore=shutil.ignore_patterns('__pycache__'))
cases = ROOT / 'code' / 'runs' / 'current' / 'cases'
if cases.exists():
    shutil.copytree(cases, stage / 'traces')
for name in ('usage.jsonl', 'manifest_all.json', 'manifest_samples.json'):
    src = ROOT / 'code' / 'runs' / 'current' / name
    if src.exists():
        shutil.copy(src, stage / name)
target = ROOT / 'code.zip'
target.unlink(missing_ok=True)
with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(stage.rglob('*')):
        if f.is_file():
            z.write(f, f.relative_to(stage))
print(target, f'{target.stat().st_size / 1e6:.1f} MB')
