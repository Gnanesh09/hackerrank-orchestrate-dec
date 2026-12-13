# Agent evaluation

Hybrid structural checks and model-based review; not official scoring.

| Case | Verdict | Issues |
|---|---|---|
| case_58 | error | APIStatusError: Error code: 413 - {'error': {'message': 'Request too large for model `qwen/qwen3.8-27b` in organization `org_01k1k1sbejfr9rmjghg54srg42` service tier `on_demand` on input tokens per minute (ITPM): Limit 7000, Requested 8140, please reduce your message size and try again. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing', 'type': 'tokens', 'code': 'rate_limit_exceeded'}} |
