## Briefing: Defensive AppSec, OWASP API Top 10 & AI Attack Surfaces

Production Python APIs rarely fail from exotic cryptography bugs—they fail at trust boundaries where user-controlled IDs, JSON payloads, outbound URLs, or file paths reach internal resources unchecked.

### 1. OWASP API Security Top 10 Essentials
* **API1 — Broken Object Level Authorization (BOLA / IDOR):** Every endpoint touching a tenant-owned resource—including secondary routes such as `/export` or `/download`—must verify `tenant_id` and `owner_id` against the authenticated actor. Return HTTP `404` instead of `403` on unauthorized object lookups so attackers cannot enumerate valid IDs.
* **API3 — Broken Object Property Level Authorization (BOPLA / Mass Assignment):** Never bind raw JSON directly onto persistence records. Lock Pydantic request schemas with `ConfigDict(extra="forbid")` and return explicit public response DTOs that strip internal flags (`audit_secret`, `internal_risk_flag`).
* **API7 — Server-Side Request Forgery (SSRF):** Hostname substring checks fail against `http://169.254.169.254`, embedded userinfo (`https://ok.com@127.0.0.1`), DNS records returning IPv4-mapped IPv6 (`::ffff:169.254.169.254`), and `302` redirects. Validate scheme, reject URL credentials, unwrap `ipv4_mapped` on every resolved IP, and re-validate every redirect hop before fetching.

### 2. Password Storage, Timing Parity & Confinement
* Use memory-hard key derivation (`hashlib.scrypt`) with a CSPRNG salt (`secrets.token_bytes`) stored in a versioned PHC-style string (`algorithm$n$r$p$salt$digest`), compare digests via `hmac.compare_digest`, and execute a dummy verification when the username/key is absent so response latency does not leak valid accounts.
* Confine uploaded or exported files by rejecting null bytes, checking `Path.resolve().is_relative_to(base_root)`, and blocking symlinks. Use `yaml.safe_load` with size/depth caps, `shell=False` with `--` option terminators, and explicit allowlists for SQL `ORDER BY` identifiers.

### 3. Why AI & Agentic Backends Amplify Classic AppSec Flaws
* LLM tool callers and RAG pipelines introduce **Indirect Prompt Injection** and **Excessive Agency**: untrusted retrieved text or web pages can steer a model into invoking a `fetch_url`, `read_file`, or `query_records` tool with attacker-chosen arguments.
* If those backend tools lack SSRF IP validation, symlink-safe path confinement, or pre-retrieval tenant ACLs, a single prompt injection becomes a **Confused Deputy** breach across tenants or cloud metadata endpoints.
