## PR Review: Classic Python Footguns in Legacy Code

Even experienced developers coming from JavaScript, Go, or Java regularly merge three sneaky Python traps during their first week:

1. **Shared Mutable Default Arguments (`= []` / `= {}`):** Evaluates once at function definition time (`def`), leaking entries across subsequent requests.
2. **Binary `float` for Money:** Calling `round(float_val, 2)` after binary addition still fails exact accounting checks.
3. **Bare `except:` Clauses:** Swallows `KeyboardInterrupt`, `SystemExit`, `asyncio.CancelledError`, and unexpected `TypeError`/`NameError` programming mistakes without telemetry.

Inspect the PR diff carefully and flag every hazard that breaks correctness or runtime safety.
