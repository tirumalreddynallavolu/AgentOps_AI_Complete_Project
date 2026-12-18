# Validation report

The following checks were executed during creation on a local Python 3.12 environment.

| Check | Result |
|---|---|
| Backend pytest suite | 5 passed |
| Real MCP stdio client/server integration | Passed |
| Approval gate and restart persistence | Passed |
| Duplicate approval handling | Passed |
| WebSocket event delivery and workspace memory recall | Passed |
| Tool retry after simulated timeout | Passed |
| Low-score revision route and needs_review status | Passed |
| Five-case demo benchmark | 5/5 passed |
| Vite production build | Passed |
| Playwright browser smoke test (Chromium) | Passed: template, approval, execution, report, evaluation, memory, responsive layout |

All five benchmark cases scored 93/100 **under the deterministic demo rubric** and successfully executed required real MCP protocol calls against fictional fixture data. Wall-clock durations in this particular local run were approximately 1.0 second per case including polling; these are not load-test results, production metrics, or evidence of LLM accuracy.

## Reproduction

- In backend: `python -m pytest -q` (after installing requirements-dev.txt).
- With backend running: `python scripts/evaluate.py --mode demo`.
- In frontend: `npm ci && npm run build`.
- With both servers running: `npx playwright install chromium`, then `npm run test:e2e`.

## Not validated in this environment

- Live OpenAI integration: implemented using the actual SDK structured-output interface, but not executed without the user's API key.
- Docker Compose/PostgreSQL/Redis integration: configured; the direct test environment used SQLite without Redis and did not have Docker. Run Compose on your own machine to test these services.
- No real enterprise datasets, user authentication, deployment, multi-worker durability or production load testing.

The MCP SDK and pytest emitted dependency-level warnings during testing; tests still passed. This is a working development/portfolio project, not a production-certified application.
