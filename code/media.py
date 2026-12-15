"""Vision descriptions of ad media, cached per file.

Frames are extracted with ffmpeg (no Python imaging dependency). Used only for
cases where a signed placement note makes eligibility depend on what the
creative actually shows.
"""
import base64
import os
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

PROMPT = ('You are logging what an ad creative literally shows so a media buyer can check it against a placement '
          'specification. The images are {kind}. For each image give one line: "<label>: <what is visible>". Cover '
          'people and what they do, camera angle and framing (front, side, close-up), products and their colour, '
          'setting, every piece of on-screen text or signage verbatim, UI elements, and addresses or place names. '
          'Do not guess anything that is not visible. Reply as JSON: {{"frames": [{{"label": "...", "shows": "..."}}], '
          '"summary": "one sentence"}}')


def ffmpeg():
    return shutil.which('ffmpeg')


def duration(path):
    try:
        out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return float(out)
    except Exception:
        return None


def frames(path, tmp, max_frames=None):
    """Returns [(label, jpeg_path)] scaled to 512px wide."""
    # The vision model accepts a limited number of images per request.
    max_frames = max_frames or int(os.environ.get('GROQ_VISION_MAX_IMAGES', '3'))
    path = Path(path)
    out = []
    if path.suffix.lower() in ('.mp4', '.mov', '.webm', '.m4v'):
        d = duration(path) or 0
        n = max(1, min(max_frames, int(d) + 1 if d else 1))
        times = [round(d * (i + 0.5) / n, 2) for i in range(n)] if d else [0]
        for i, t in enumerate(times):
            target = Path(tmp) / f'f{i}.jpg'
            subprocess.run([ffmpeg(), '-v', 'error', '-y', '-ss', str(t), '-i', str(path), '-frames:v', '1',
                            '-vf', 'scale=512:-2', '-q:v', '6', str(target)], capture_output=True, timeout=60)
            if target.exists():
                out.append((f'{int(t // 60):02d}:{t % 60:04.1f}', target))
    else:
        target = Path(tmp) / 'img.jpg'
        subprocess.run([ffmpeg(), '-v', 'error', '-y', '-i', str(path), '-vf', 'scale=512:-2', '-q:v', '6', str(target)],
                       capture_output=True, timeout=60)
        if target.exists():
            out.append((path.name, target))
    return out


def describe(client, dataset, media_path, cache_dir, case_id):
    """Describe one ad's media (possibly several files, newline separated)."""
    if not ffmpeg():
        return None
    results = []
    files = [p.strip() for p in (media_path or '').splitlines() if p.strip()]
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    for rel in files[:8]:
        src = Path(dataset) / rel
        if not src.exists():
            continue
        key = hashlib.sha256(src.read_bytes()).hexdigest()
        cached = cache_dir / f'{key}.json'
        if cached.exists():
            results.append(json.loads(cached.read_text()))
            continue
        with tempfile.TemporaryDirectory() as tmp:
            fr = frames(src, tmp)
            if not fr:
                continue
            is_video = len(fr) > 1 or src.suffix.lower() == '.mp4'
            content = [{'type': 'text', 'text': PROMPT.format(
                kind='frames of one video at timestamps ' + ', '.join(l for l, _ in fr) if is_video else 'one still image')}]
            for _, p in fr:
                content.append({'type': 'image_url', 'image_url': {
                    'url': 'data:image/jpeg;base64,' + base64.b64encode(p.read_bytes()).decode()}})
        from llm import parse_json
        text, _ = client.chat('vision', [{'role': 'user', 'content': content}], case_id, 'media_description', max_tokens=500)
        try:
            data = parse_json(text)
        except Exception:
            data = {'summary': text[:400], 'frames': []}
        entry = {'file': rel, 'duration_s': duration(src) if is_video else None,
                 'summary': str(data.get('summary', ''))[:300],
                 'frames': [{'label': str(f.get('label', ''))[:20], 'shows': str(f.get('shows', ''))[:260]}
                            for f in data.get('frames', [])[:6] if isinstance(f, dict)]}
        cached.write_text(json.dumps(entry, ensure_ascii=False))
        results.append(entry)
    return results or None
