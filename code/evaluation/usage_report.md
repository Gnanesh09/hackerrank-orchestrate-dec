# Usage report

Source: `code/runs/current/usage.jsonl` (207 logged requests).

| Role | Model | Calls | Cache hits | Errors | Prompt tokens | Completion tokens | Retries | Avg latency (s) | Est. cost (USD) |
|---|---|---|---|---|---|---|---|---|---|
| text | openai/gpt-oss-120b | 79 | 86 | 0 | 116,495 | 34,438 | 52 | 1.39 | 0.0381 |
| vision | qwen/qwen3.8-27b | 35 | 0 | 7 | 79,588 | 12,692 | 33 | 1.20 | n/a |

Total: 196,083 prompt + 47,130 completion tokens. Estimated cost $0.0381 at the list prices in `code/llm.py` (an estimate; free-tier usage is billed at $0).
