## PR Review: Fragile Mocks & Leaky Service Boundaries

High unit-test coverage means nothing if the test suite proves only that your mocks were called while real production invariants silently break. When reviewing changes across service and test boundaries, evaluate four recurring risk classes:

### 1. Boundary Isolation & Test Doubles
* **Test behavior, not private helpers:** Patching internal methods of the class under test hides real business math (such as tax or rounding logic) and breaks whenever private helpers are refactored.
* **Keep unit tests deterministic:** Unit tests should inject lightweight in-memory `Protocol` fakes/stubs rather than instantiating concrete database repositories or live external payment SDKs.

### 2. Service Return Contracts & Credential Hygiene
* **Project explicit DTOs at boundaries:** Returning live ORM entities past the service layer leaks persistence schema details and risks `DetachedInstanceError` once the database session closes.
* **Contain secrets until the outbound call:** `SecretStr` protects credentials from appearing in `repr()`, logs, and serialized API payloads—unwrap secrets only at the exact external client call, never in return values.

Review the diff in PR #219 carefully and identify every architectural and testing defect before merge.
