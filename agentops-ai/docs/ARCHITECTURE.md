# AgentOps AI — Engineering design

## Components and responsibility

| Component | Responsibility |
|---|---|
| React + Vite | Workflow creation, run list, approval, trace, plan, evidence, report, evaluator view, recalled memory |
| FastAPI | REST contracts and WebSocket event delivery; lifecycle and task dispatch |
| LangGraph | Planner, approval checkpoint, executor, synthesizer, evaluator, finalizer; branches and bounded revision |
| MCP client/server | Actual stdio protocol handshake, discovery and allowlisted calls to three read-only fictional tools |
| OpenAI | Live structured planning, report synthesis, and separate evaluator request |
| PostgreSQL / SQLite | Durable run state, event audit rows, memory |
| Redis | Optional short-lived cache for repeated read-only tool results |
| Docker Compose | Local infrastructure and web reverse proxy |

## Graph semantics

1. **planner**: loads up to three recent completed memory entries for the same workspace and mode. Produces a validated Plan with one to three distinct tool steps. Live agent uses tool catalog and goal; demo uses keyword-based rules.
2. **approval**: conditionally writes the plan and recalled memory into durable run state and sets status awaiting_approval. No tool calls occur until approved. The application uses a durable DB checkpoint, not LangGraph's native checkpoint/interrupt API.
3. **executor**: initial approval resumes at this node. MCP discovery confirms tool availability; calls run concurrently using asyncio.gather. Each call times out, retries up to three attempts and uses an optional Redis cache, with ordered audit rows. Failed tool calls are retained as structured failures rather than silently dropped.
4. **synthesizer**: combines available outputs into a typed Report; explicitly discloses synthetic data and missing evidence.
5. **evaluator**: grades relevance, groundedness, completeness and clarity, each 0–100; score is their rounded arithmetic mean. Live uses a separate model request. Demo is a deterministic rubric; it does not test semantic correctness.
6. **conditional revision**: score below 80 triggers one synthesis revision using evaluator feedback. After the second evaluation, or any score >=80, finalize.
7. **finalizer**: marks completed only when score >=80 and every tool call succeeded, else needs_review. Successful summaries are persisted as memory.

## State transitions

queued → running → awaiting_approval → queued → running → completed / needs_review / failed
awaiting_approval → rejected
queued / running → interrupted on shutdown/restart
failed / needs_review / rejected / interrupted → queued when manually retried

Atomic status checks prevent duplicate approval or duplicate in-process runner claims. Pending approval survives a process restart. Retrying resets the output snapshot but retains execution trace events. The executor is limited to four concurrent workflows by default, with each run's tool steps fan-out concurrently. SQLite/Postgres writes are transactionally serialized for each run update. The runner is intentionally single-process; never scale replicas or workers without replacing job scheduling and recovery.

## API

| Method | Endpoint | Behavior |
|---|---|---|
| GET | /api/health | Runtime status and mode capability |
| GET | /api/runs | Recent 100 run snapshots |
| POST | /api/runs | Create workflow (201) |
| GET | /api/runs/{id} | Run snapshot |
| GET | /api/runs/{id}/events?after=0 | Ordered audit events after cursor, up to 500 |
| POST | /api/runs/{id}/approval | Approve/reject pending plan (409 for invalid transition) |
| POST | /api/runs/{id}/retry | Retry eligible terminal run (409 otherwise) |
| GET | /api/memory/{workspace} | Most recent 20 completed summaries |
| WS | /ws/runs/{id}?after=0 | Snapshot + event batch + cursor; client reconnects and deduplicates |

POST create example:

```json
{
  "goal": "Analyze support operations and automation savings",
  "workspace": "portfolio",
  "require_approval": true,
  "mode": "demo"
}
```

POST approval body:

```json
{"approve": true, "note": "Reviewed synthetic evidence plan"}
```

The browser's WebSocket reconnects using the last seen event sequence. Events are fetched from persistent storage rather than delivered only in memory, so disconnected clients can recover the trace. Polling occurs in the WebSocket server every 500 ms; a production platform should use a pub/sub fan-out with durable backfill.

## Persistence

- runs: id, status, workspace, updated_at, serialized state
- events: monotonically increasing seq, run_id, UTC timestamp, stage, level, message, JSON detail
- memory: workspace, run_id (unique), timestamp, content (goal, summary, recommendations, mode)

State snapshots make the prototype simple; append-only events preserve the chronological history. The store selects SQLite or Psycopg PostgreSQL based on DATABASE_URL. Both use parameterized values. The Redis cache has a 120-second TTL with versioned, hashed keys; only read-only synthetic tool results are cached. A cache error does not prevent tool execution.

## Design tradeoffs

- Approval pause is an application-level durable checkpoint. It persists the exact plan and memory snapshot, but is not a general-purpose native LangGraph checkpoint implementation.
- Demo deliberately does not pretend to be an LLM. The live mode is the only genuine LLM-as-judge path.
- An independent judge prompt is not independent ground truth: use a labeled dataset, blinded human review, and calibration before making accuracy claims.
- Live uses the same synthetic MCP tools; integrating authenticated company APIs would require permission and security review.
- This service is a local prototype with one worker and no auth. Workspace names do not enforce tenant security. No sensitive or real company data should be provided.
