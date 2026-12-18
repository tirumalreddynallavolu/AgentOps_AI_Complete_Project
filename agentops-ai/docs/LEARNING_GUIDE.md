# Build and explain AgentOps AI yourself

Use this project as a learning baseline, not just a resume keyword list.

## Week 1 — Backend and persistence
- Trace POST /api/runs to Store.create and Engine.run.
- Add a test for invalid goals or duplicated approvals.
- Compare SQLite and PostgreSQL behavior, inspect schema and transactions.
- Explain why a conditional status update protects against duplicate execution.

## Week 2 — Agents and tools
- Inspect LangGraph nodes and conditional edges in engine.py.
- Add a new safe read-only MCP tool with fixture data, and update the allowlist, plan schema and prompts.
- Observe parallel tool trace events and retry behavior.
- Experiment with a forced timeout in a test and verify the workflow is marked needs_review if evidence is missing.

## Week 3 — Evaluations and memory
- Run the benchmark in demo mode, save your measured outputs.
- Configure live mode with your own API key. Compare actual structured planning and judge feedback.
- Design a small labeled evaluation dataset for a specific workflow; manually assess groundedness and compare model scores.
- Explain why memory is separated by workspace and mode and why retrieved data must not be treated as instructions.

## Week 4 — Frontend, deployment and portfolio
- Inspect React's selected-run state and reconnect cursor.
- Run Docker Compose and verify PostgreSQL persistence and Redis cache hits.
- Run CI checks and capture screenshots or a short demonstration video using your own completed workflows.
- Add a new feature you can explain independently (for example, per-tool elapsed time, exportable audit trace, or a stronger rubric).

## Interview questions to practice

1. Why use a graph rather than a chain of prompts? How are graph branches represented?
2. How does durable approval work after restarting the API?
3. What makes MCP different from hard-coded local Python helper functions?
4. Why do you use structured outputs and validate tool names?
5. How do concurrent calls, retries and cache behavior interact?
6. What is the difference between deterministic rubric scores and LLM-as-judge results?
7. How would you protect against prompt injection, malicious tools and unauthorized approvals?
8. What would you change to deploy across multiple API workers?
9. How do you recover WebSocket events after a disconnection?
10. What measurable experiment did you run, and what are its limitations?

## Resume bullets after your implementation and verification

- Developed a multi-agent workflow orchestration platform using Python, FastAPI, LangGraph and MCP, supporting structured task plans, allowlisted tool selection, parallel tool execution, and durable human approval checkpoints.
- Implemented persistent workspace memory, conditional graph routing, retry/backoff, execution tracing and React/WebSocket monitoring with PostgreSQL/SQLite and optional Redis caching.
- After testing live mode with an API key: Integrated OpenAI structured outputs and LLM-as-judge evaluation, enabling rubric-based scoring and a bounded evaluator-driven report revision loop.

Only claim the work and tests you actually perform. Add throughput, latency, cost, accuracy or improvement metrics only after measuring them with a reproducible method.
