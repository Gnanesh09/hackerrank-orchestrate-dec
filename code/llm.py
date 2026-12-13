"""Small Groq client: independent text / vision / evaluator models, retry on
rate limits, key rotation, on-disk response cache and usage accounting.

Environment (set as Replit Secrets or in .env, never in code):
  GROQ_API_KEY or GROQ_API_KEYS (comma separated, rotated on 429)
  GROQ_TEXT_MODEL, GROQ_VISION_MODEL, GROQ_EVAL_MODEL
  GROQ_MAX_RETRIES, GROQ_MAX_WAIT_S, GROQ_MIN_INTERVAL_S
"""
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = os.environ.get('GROQ_BASE_URL', 'https://api.groq.com/openai/v1') + '/chat/completions'
DEFAULTS = {'text': 'openai/gpt-oss-120b',
            'vision': 'qwen/qwen3.8-27b',
            'eval': 'qwen/qwen3.8-27b'}
# USD per million tokens (input, output). Used only for the cost estimate;
# override with GROQ_PRICES='{"model": [in, out]}' when prices change.
PRICES = {'llama-3.3-70b-versatile': (0.59, 0.79), 'llama-3.1-8b-instant': (0.05, 0.08),
          'meta-llama/llama-4-scout-17b-16e-instruct': (0.11, 0.34),
          'openai/gpt-oss-120b': (0.15, 0.60), 'openai/gpt-oss-20b': (0.075, 0.30)}
PRICES.update({k: tuple(v) for k, v in json.loads(os.environ.get('GROQ_PRICES', '{}')).items()})


def load_dotenv(path):
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        m = re.match(r'\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$', line)
        if m and not line.lstrip().startswith('#'):
            os.environ.setdefault(m.group(1), m.group(2).strip('"\''))


def models_for(role):
    """Each role takes one model or a comma-separated fallback list."""
    raw = os.environ.get({'text': 'GROQ_TEXT_MODEL', 'vision': 'GROQ_VISION_MODEL', 'eval': 'GROQ_EVAL_MODEL'}[role]) or DEFAULTS[role]
    return [m.strip() for m in raw.split(',') if m.strip()]


def model_for(role):
    return models_for(role)[0]


def keys():
    raw = os.environ.get('GROQ_API_KEYS') or os.environ.get('GROQ_API_KEY') or ''
    return [k.strip() for k in raw.split(',') if k.strip()]


def available():
    return bool(keys())


class BudgetExhausted(RuntimeError):
    pass


class Groq:
    def __init__(self, cache_dir, usage_path):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.usage_path = Path(usage_path)
        self.lock = threading.Lock()
        self.key_index = 0
        self.last_call = 0.0
        self.dead_models = {}
        self.max_retries = int(os.environ.get('GROQ_MAX_RETRIES', '6'))
        self.max_wait = float(os.environ.get('GROQ_MAX_WAIT_S', '90'))
        self.min_interval = float(os.environ.get('GROQ_MIN_INTERVAL_S', '0'))

    def record(self, entry):
        with self.lock, self.usage_path.open('a') as f:
            f.write(json.dumps(entry) + '\n')

    def chat(self, role, messages, case_id, purpose, max_tokens=900, json_mode=True):
        """Returns (text, usage dict). Tries each configured model for the role in
        order; a model whose rate limit needs longer than GROQ_MAX_WAIT_S is
        skipped for the rest of the run. Raises BudgetExhausted when none is left."""
        last = None
        for model in models_for(role):
            if model in self.dead_models:
                last = BudgetExhausted(self.dead_models[model])
                continue
            try:
                return self._chat(model, role, messages, case_id, purpose, max_tokens, json_mode)
            except BudgetExhausted as ex:
                last = ex
        raise last or BudgetExhausted('no model configured')

    def _chat(self, model, role, messages, case_id, purpose, max_tokens, json_mode):
        body = {'model': model, 'messages': messages, 'temperature': 0, 'max_tokens': max_tokens}
        if json_mode:
            body['response_format'] = {'type': 'json_object'}
        if 'gpt-oss' in model:
            body['reasoning_effort'] = os.environ.get('GROQ_REASONING_EFFORT', 'low')
        digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        cached = self.cache_dir / f'{digest}.json'
        if cached.exists():
            hit = json.loads(cached.read_text())
            self.record({'case_id': case_id, 'purpose': purpose, 'role': role, 'model': model, 'cached': True,
                         'prompt_tokens': 0, 'completion_tokens': 0, 'saved_tokens': hit['usage'].get('total_tokens', 0)})
            return hit['text'], dict(hit['usage'], cached=True)
        ks = keys()
        if not ks:
            raise BudgetExhausted('no GROQ_API_KEY configured')
        error = None
        tried_keys = 0
        for attempt in range(self.max_retries):
            wait = self.min_interval - (time.time() - self.last_call)
            if wait > 0:
                time.sleep(wait)
            key = ks[self.key_index % len(ks)]
            req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
                'Authorization': f'Bearer {key}', 'Content-Type': 'application/json', 'User-Agent': 'adoracle/1.0'})
            started = time.time()
            self.last_call = started
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    data = json.loads(resp.read())
                text = data['choices'][0]['message']['content'] or ''
                usage = data.get('usage', {})
                usage = {'prompt_tokens': usage.get('prompt_tokens', 0), 'completion_tokens': usage.get('completion_tokens', 0),
                         'total_tokens': usage.get('total_tokens', 0)}
                cached.write_text(json.dumps({'text': text, 'usage': usage, 'model': model}))
                self.record({'case_id': case_id, 'purpose': purpose, 'role': role, 'model': model, 'cached': False,
                             'latency_s': round(time.time() - started, 2), 'retries': attempt, **usage})
                return text, usage
            except urllib.error.HTTPError as ex:
                detail = ex.read().decode('utf-8', 'replace')[:300]
                error = f'HTTP {ex.code}: {detail}'
                if ex.code == 429:
                    retry_after = float(ex.headers.get('retry-after') or 0) or min(2 ** attempt * 2, 60)
                    if len(ks) > 1 and tried_keys < len(ks) - 1:
                        self.key_index += 1
                        tried_keys += 1
                        continue
                    if retry_after > self.max_wait:
                        self.dead_models[model] = f'{model}: rate limit needs {retry_after:.0f}s wait ({detail[:120]})'
                        self.record({'case_id': case_id, 'purpose': purpose, 'role': role, 'model': model,
                                     'error': 'rate limit exhausted for this run'})
                        raise BudgetExhausted(self.dead_models[model])
                    tried_keys = 0
                    time.sleep(retry_after + 0.5)
                elif ex.code == 400 and json_mode and 'json' in detail.lower():
                    body.pop('response_format', None)  # model produced invalid JSON; retry as plain text
                elif ex.code in (500, 502, 503, 504):
                    time.sleep(min(2 ** attempt, 30))
                else:
                    break  # 401/403/404/413: retrying the same request cannot help
            except (urllib.error.URLError, TimeoutError, OSError) as ex:
                error = f'network: {ex}'
                time.sleep(min(2 ** attempt, 30))
        self.record({'case_id': case_id, 'purpose': purpose, 'role': role, 'model': model, 'error': error})
        raise RuntimeError(error or 'request failed')


def parse_json(text):
    text = text.strip()
    m = re.search(r'\{.*\}', text, re.S)
    return json.loads(m.group(0) if m else text)


def summarize_usage(usage_path):
    """Aggregate the JSONL usage log into totals per role/model with a cost estimate."""
    rows = [json.loads(l) for l in Path(usage_path).read_text().splitlines()] if Path(usage_path).exists() else []
    agg = {}
    for r in rows:
        a = agg.setdefault((r.get('role'), r.get('model')), {'calls': 0, 'cached': 0, 'errors': 0, 'prompt_tokens': 0,
                                                             'completion_tokens': 0, 'saved_tokens': 0, 'retries': 0, 'latency_s': 0.0})
        if r.get('error'):
            a['errors'] += 1
            continue
        if r.get('cached'):
            a['cached'] += 1
            a['saved_tokens'] += r.get('saved_tokens', 0)
            continue
        a['calls'] += 1
        for k in ('prompt_tokens', 'completion_tokens', 'retries', 'latency_s'):
            a[k] += r.get(k, 0)
    for (role, model), a in agg.items():
        p = PRICES.get(model)
        a['est_cost_usd'] = round((a['prompt_tokens'] * p[0] + a['completion_tokens'] * p[1]) / 1e6, 4) if p else None
    return agg, rows
