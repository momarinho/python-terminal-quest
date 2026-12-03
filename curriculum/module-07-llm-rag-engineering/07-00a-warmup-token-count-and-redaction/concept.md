## Beginner Warm-Up 1: Token Estimation & Secret Scrubbing

Two guardrails every AI engineer runs before sending prompts to an LLM API: estimating token size (`ceil(len / 4)`) and scrubbing credentials with `re.sub(...)`:

```python
import math
import re

def approx_tokens(prompt: str) -> int:
    return math.ceil(len(prompt) / 4) if prompt else 0

def scrub_gh_token(text: str) -> str:
    return re.sub(r"ghp_[A-Za-z0-9]{8,}", "[TOKEN_REDACTED]", text)
```

### Challenge
Open `warmup.py` and implement:
* `estimate_tokens(text)` -> `ceil(len(text) / 4)`, returning `0` when `text` is empty
* `redact_api_key(text)` -> replace `'sk-<6+ alphanumeric chars>'` tokens with `'[REDACTED]'`
