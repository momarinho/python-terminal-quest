---
name: v2-wave-verifier
description: >-
  Use when verifying a completed v2 wave, running full ruff/pytest checks,
  building the frontend bundle, or auditing git branch isolation.
---

# V2 Wave Verifier Checklist

Run these checks deterministically after integrating worker outputs for any wave:

## 1. Static Analysis & Tests

1. Repository-wide lint:
   ```bash
   uv run --frozen ruff check .
   ```
2. Strict solution lint across `module-01`..`module-10` (when present):
   ```bash
   .venv/bin/ruff check --no-cache --select E,F,B,UP --ignore E501 curriculum/module-0[1-9]-*/**/solution/*.py curriculum/module-10-*/**/solution/*.py
   ```
3. Full test suite:
   ```bash
   uv run --frozen pytest -v
   ```

## 2. Frontend Build (Whenever `web/src/` Changes)

Build `web/dist/` using `node:22-slim` (glibc-compatible with `web/node_modules/@rollup/rollup-linux-x64-gnu`; avoid `alpine` musl) and verify zero TypeScript errors:

```bash
docker run --rm -v "$PWD/web:/app" -w /app node:22-slim sh -c "npx tsc --noEmit && npm run build"
```

## 3. Curriculum & Branch Hygiene Checks

1. Verify `docs/V2_MASTER_PLAN.yaml` consistency for the completed wave (module count, 7 stages per module, expected `BOSS` and assessment stages, Portfolio Gates).
2. Verify `git branch` is `v2-ai-agentic-platform` and `main` remains untouched at its base commit (`git log -n 1 --oneline main`).
3. Verify `git status --short` has no unintended scratch files before creating the wave's atomic commit.
