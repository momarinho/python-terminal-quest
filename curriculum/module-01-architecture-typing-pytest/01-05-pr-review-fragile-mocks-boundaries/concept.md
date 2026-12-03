## PR Review: Fragile Mocks & Leaky Service Boundaries

High unit-test coverage means nothing if tests mock away the domain logic (`_compute_tax`), instantiate concrete `PostgresRepo()` infrastructure directly, leak raw ORM models past service boundaries, or serialize `SecretStr` values into response payloads.

Review the diff in PR #219 and flag every architectural and testing defect before merge.
