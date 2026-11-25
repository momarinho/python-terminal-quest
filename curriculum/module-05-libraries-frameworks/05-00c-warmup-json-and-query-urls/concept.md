## Beginner Warm-Up 3: JSON & URL Query Strings

HTTP APIs speak JSON payloads (`json.loads`) and percent-encoded URL query strings (`urllib.parse.urlencode`)—concepts that `requests.Session` (`.get(..., timeout=...)`, `.json()`) and `BeautifulSoup` build directly upon in `05-05` and `05-06`:

```python
import json
from urllib.parse import urlencode

def extract_version(raw_payload: str) -> str:
    obj = json.loads(raw_payload)
    return str(obj.get("version", "0.0.0"))

def attach_query_params(endpoint: str, query: dict[str, str]) -> str:
    return f"{endpoint}?{urlencode(query)}"
```

### Challenge
Open `warmup.py` and complete:
* `decode_status(raw_json)` -> parse JSON string and return `'status'` or `'unknown'` if missing
* `build_query_url(base_url, params)` -> attach `urlencode(params)` after `?` on `base_url`
