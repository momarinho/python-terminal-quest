## Briefing: Ports, Adapters & Structural `Protocol` Fakes

Production Python services become unmaintainable when routers, SQL queries, environment secrets, and business math live in one tightly coupled file.

### Core Track 1 Design Principles
1. **Unidirectional Dependency Rule (`api -> service -> domain <- adapters`):**
   * `domain` holds pure models, discriminated unions, and `Decimal` calculations.
   * `ports` defines narrow `typing.Protocol` interfaces (`charge(...)`, `save(...)`).
   * `service` orchestrates domain + ports—never importing FastAPI `Request` or SQLAlchemy `Session`.
2. **`TYPE_CHECKING` Guard for Static Types Only:**
   * If two modules need type annotations without runtime import cycles, guard type-only imports inside `if TYPE_CHECKING:`.
3. **Why Fakes Beat `unittest.mock.patch`:**
   * Patching `"myapp.service.requests.post"` couples tests to module structure; injecting a `FakeGateway` / `InMemoryRepo` implementing a `Protocol` verifies real contracts across refactors.
