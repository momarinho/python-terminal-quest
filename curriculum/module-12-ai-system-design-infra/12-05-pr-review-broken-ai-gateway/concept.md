# PR Review: Production Hazards in an AI Gateway Client

Mocked unit tests almost always pass on the happy path—where fake HTTP transports return in 1 millisecond and never hang, contend, or raise exceptions. In production, three infrastructure bugs routinely turn a minor upstream brownout into a full outage and security incident:

1. **Missing Connect/Read Timeouts:** Using `timeout=None` (or omitting explicit `connect` and `read` timeouts) allows a hung TCP handshake or stalled token stream to pin a worker thread and connection pool slot indefinitely.
2. **Holding a Lock Across Network I/O:** Wrapping an upstream HTTP call inside `with self._lock:` serializes every concurrent request behind a single slow model response, destroying throughput and causing cascading request timeouts. Locks must guard only fast, in-memory state transitions.
3. **Leaking Provider Secrets in Logs & Exceptions:** Interpolating raw API keys, `Authorization` headers, or bearer tokens into `logger.error(...)` or raised `RuntimeError` messages exposes credentials to log aggregators, APM traces, and downstream error responses.

---

## Recommended FDE Reading

* [How does an LLM Gateway work?](https://outcomeschool.com/blog/llm-gateway)
* [How does Token Streaming work?](https://outcomeschool.com/blog/how-does-token-streaming-work)
