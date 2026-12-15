# AdOracle

Decides which ads to fund, where, and for how much, for each request in `dataset/marketing_requests.csv`.

## Design: exact code decides, the model only reads text and writes prose

| Step | Module | What it does |
|---|---|---|
| retrieve | `evidence.py`, `engine.load_case` | Cutoff-aware SQL over the supplied SQLite files. Nothing reported after `as_of` is read. |
| policy | `policy.py` | Parses explicit rules in the request and in signed limit records: minimum outcomes, shared caps, signed contribution terms, indivisible blocks, full-budget reservations, test prices, creative requirements. |
| decide | `engine.py` | One candidate per ad and scope, exact cent arithmetic, greedy allocation under scope, ad and shared caps. |
| review | `pipeline.py`, `llm.py`, `media.py` | Optional Groq call. The model may rule out a candidate only by quoting a signed record or the request; the quote must be found in that source or the suggestion is dropped. It also writes the rationale, a creative recommendation and one proposed test. Vision notes (ffmpeg frames) are added when a signed note depends on what the creative shows. |
| finalize | `writer.py` | Builds every CSV field. All numbers come from the engine, including test budget fields. |
| verify | `pipeline.verify_row` | Budget identity, caps, eligibility, evidence IDs, JSON shape. Model prose that breaks a check is discarded. |

The steps are nodes of a LangGraph `StateGraph`. No sample answer is read at inference; `dataset/sample_output.csv` is used only by the evaluator.

### Evidence rules the engine applies

- Qualifying outcomes: latest signed report visible at the cutoff. Operational or provisional dashboard exports never replace a signed count. A later open review makes the count pending.
- Secondary metric: latest visible report for the request's metric. Pending or missing means not fundable.
- Limits: records effective after the decision deadline are ignored. Among the rest, the latest effective record supersedes earlier ones. `remaining_capacity = 0` closes the placement.
- Ineligible scopes and peer ads are never funded.

### How comparisons are used

Completed A/B tests are reported per arm from the same confirmed counts the allocation uses (spend, outcomes, cost, secondary rate). An arm that spans several deliveries is pooled only when the assignment audit supports it; otherwise it is not funded. When more than one element changed, the finding says the difference cannot be credited to a single change. A proposed test changes one element, and its cost, available budget and `fits_budget` are computed by code.

## Layout

```text
README.md, .env.example
code/main.py            run the agent
code/evaluation/        evaluator, evaluation.md, usage_report.md
code/runs/current/      cases/<case_id>.json agent traces, usage.jsonl, run manifests
dataset/                NOT included: copy the supplied dataset folder here
```

## Setup

Run everything from the folder that contains `code/` and `dataset/`. Python 3.10 or newer.

```bash
python3 -m venv .venv && .venv/bin/pip install -r code/requirements.txt
cp .env.example .env   # add GROQ_API_KEY, or set it as a Replit Secret
```

Text, vision and evaluator models are set independently with `GROQ_TEXT_MODEL`, `GROQ_VISION_MODEL`, `GROQ_EVAL_MODEL`. Each accepts a comma-separated fallback list; the next model is used when one runs out of rate limit. Defaults: `openai/gpt-oss-120b` (text), `qwen/qwen3.8-27b` (vision and evaluator). `ffmpeg` is needed only for vision notes.

## Run

One command reproduces `output.csv`:

```bash
.venv/bin/python code/main.py --fresh      # all 500 requests -> output.csv
.venv/bin/python code/main.py --samples    # 37 worked samples
.venv/bin/python code/evaluation/main.py   # evaluation.md + usage_report.md
.venv/bin/python code/package.py           # code.zip
```

Without `--fresh` the run resumes from the saved cases. Without a key, add `--llm none` for the fully deterministic answer.

`--llm residual` is the default: the model is called only for requests where a signed note, a creative requirement or a multi-delivery test arm could change the answer (77 of 500). All other requests cost zero tokens.

Useful flags: `--llm all|residual|none`, `--no-vision`, `--fresh`, `--upgrade`, `--case case_01,case_58`.

- **Resume**: each finished case is saved in `code/runs/current/cases/<case_id>.json` (row, trace, mode). Rerunning skips finished cases. Cases that fell back to deterministic text are retried with `--upgrade`.
- **Rate limits**: 429 responses honour `retry-after`, rotate across `GROQ_API_KEYS`, and after `GROQ_MAX_WAIT_S` the case keeps its deterministic answer instead of failing the run.
- **Tokens**: one compact JSON prompt per reviewed case (about 1,900 tokens), limited to fundable placements. Vision sends at most 3 frames per file and each file is described once. Responses are cached on disk by request hash. Every call is logged to `code/runs/current/usage.jsonl`.
- **No key**: the run is complete and deterministic. Allocations and metrics are identical with or without a key unless the model review rules out a candidate with a verified quote.

## Evaluator

`code/evaluation/main.py` writes one verdict per scored case:

1. Sample regression on every field of the 37 samples: allocations, unallocated budget, each metric value and status, evidence IDs, comparison IDs, test budget fields, recommended ads.
2. Full-run audit: recomputes each decision from the databases and checks invariants. `warn` marks cases where a signed note or multi-delivery arm could change eligibility and no model review ran.
3. Optional judge model, independent of the agent models, checks the prose against the evidence table.

## Submitted run

- 500/500 rows; 423 decided by code alone, 77 with model review. 16 reviews ruled out a unit using a verified quote; exclusions that would have emptied a placement were rejected.
- Tokens: about 147,000 text (`openai/gpt-oss-120b`, 78 calls) and 92,000 vision (`qwen/qwen3.8-27b`, 35 files). See `evaluation/usage_report.md`.
- The vision model's rate limit ran out part-way: 33 of the 77 reviewed requests were reviewed on text evidence without descriptions for some of their media. Rerunning with `--upgrade` after the limit resets fills these in from cache plus the missing files.
- The judge model was not run for this submission.

## Reproducibility and known limits

- The deterministic path is exactly reproducible. Model calls use temperature 0 and are cached, but Groq does not guarantee identical text across runs.
- Creative-clearance cases that depend on what an image or video shows need the vision review. Without it the engine uses copy, CTA and asset-name matching, and where that is inconclusive it keeps the unit the sign-off was issued for. These cases are marked `warn` by the evaluator.
- Not yet parsed deterministically: requests that list bespoke fixed booking options or worst-case stress rules. They receive the standard allocation.
