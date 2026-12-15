#!/usr/bin/env python3
"""Stage and build code.zip, keeping the paths the README commands use."""
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
stage = ROOT / 'submission-stage'
shutil.rmtree(stage, ignore_errors=True)
(stage / 'code').mkdir(parents=True)
for f in sorted((ROOT / 'code').glob('*')):
    if f.is_file() and f.suffix in ('.py', '.md', '.txt'):
        shutil.copy(f, stage / 'code' / f.name)
shutil.copy(ROOT / 'code' / 'README.md', stage / 'README.md')
shutil.copy(ROOT / '.env.example', stage / '.env.example')
shutil.copytree(ROOT / 'code' / 'evaluation', stage / 'code' / 'evaluation', ignore=shutil.ignore_patterns('__pycache__'))
run = ROOT / 'code' / 'runs' / 'current'
(stage / 'code' / 'runs' / 'current').mkdir(parents=True)
if (run / 'cases').exists():  # scored agent traces, one JSON per case
    shutil.copytree(run / 'cases', stage / 'code' / 'runs' / 'current' / 'cases')
for name in ('usage.jsonl', 'manifest_all.json', 'manifest_samples.json'):
    if (run / name).exists():
        shutil.copy(run / name, stage / 'code' / 'runs' / 'current' / name)
target = ROOT / 'code.zip'
target.unlink(missing_ok=True)
with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(stage.rglob('*')):
        if f.is_file():
            z.write(f, f.relative_to(stage))
print(target, f'{target.stat().st_size / 1e6:.1f} MB')
