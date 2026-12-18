from contextlib import asynccontextmanager
import asyncio
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from .config import Settings
from .models import RunCreate, Approval
from .store import Store, now
from .tools import MCPTools
from .engine import Engine

TERMINAL={"completed","failed","needs_review","rejected","interrupted"}

def create_app(settings=None):
    settings=settings or Settings.from_env()
    store=Store(settings.database_url)
    tools=MCPTools(settings,store)
    tasks=set()

    @asynccontextmanager
    async def lifespan(app):
        store.init()
        store.recover_interrupted()
        await tools.start()
        app.state.engine=Engine(settings,store,tools)
        try:
            yield
        finally:
            for task in list(tasks):
                task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
            await tools.close()
            if app.state.engine.ai.client:
                await app.state.engine.ai.client.close()

    app=FastAPI(title="AgentOps AI",version="1.0.0",lifespan=lifespan)
    app.add_middleware(CORSMiddleware,allow_origins=settings.origins.split(","),allow_methods=["GET","POST"],allow_headers=["Content-Type"])

    def get(rid):
        run=store.get(rid)
        if run is None:
            raise HTTPException(404,"Workflow not found")
        return run

    def schedule(rid):
        task=asyncio.create_task(app.state.engine.run(rid))
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    @app.get("/api/health")
    async def health():
        return {"status":"ok","live_available":bool(settings.openai_api_key and not settings.demo_mode),
                "database":"postgresql" if store.pg else "sqlite","redis_connected":bool(tools.cache),
                "engine":"LangGraph","transport":"MCP stdio"}

    @app.get("/api/runs")
    async def runs():
        return store.list()

    @app.post("/api/runs",status_code=201)
    async def create(req: RunCreate):
        if not req.goal.strip() or len(req.goal.strip())<8:
            raise HTTPException(422,"Describe your goal in at least eight characters.")
        if req.mode=="live" and (settings.demo_mode or not settings.openai_api_key):
            raise HTTPException(400,"Live mode needs DEMO_MODE=false and OPENAI_API_KEY on the backend.")
        run=store.create(req)
        schedule(run["id"])
        return run

    @app.get("/api/runs/{rid}")
    async def detail(rid: str):
        return get(rid)

    @app.get("/api/runs/{rid}/events")
    async def events(rid: str,after: int=0):
        get(rid)
        return store.events(rid,after)

    @app.post("/api/runs/{rid}/approval")
    async def approve(rid: str,decision: Approval):
        get(rid)
        status="queued" if decision.approve else "rejected"
        run=store.update(rid,{"status":status,"stage":"approval","approval":{**decision.model_dump(),"ts":now()}},
                         expected={"awaiting_approval"},event=("approval","info","Human approved plan" if decision.approve else "Human rejected plan",{"note":decision.note}))
        if not run:
            raise HTTPException(409,"Workflow is not awaiting approval")
        if decision.approve:
            schedule(rid)
        return run

    @app.post("/api/runs/{rid}/retry")
    async def retry(rid: str):
        get(rid)
        run=store.update(rid,{"status":"queued","stage":"queued","plan":None,"results":[],"report":None,"evaluation":None,
                              "evaluations":[],"revision":0,"error":None,"approval":None,"approval_memory":[],"memory_used":0},
                         expected={"failed","needs_review","interrupted","rejected"},
                         event=("queued","info","Manual retry requested; previous trace retained",{}))
        if not run:
            raise HTTPException(409,"Only failed, interrupted, rejected or review-needed runs can be retried")
        schedule(rid)
        return run

    @app.get("/api/memory/{workspace}")
    async def memory(workspace: str):
        return store.recent_memory(workspace)

    @app.websocket("/ws/runs/{rid}")
    async def live(websocket: WebSocket,rid: str):
        origin=websocket.headers.get("origin")
        if origin and origin not in settings.origins.split(","):
            await websocket.close(code=1008)
            return
        if not store.get(rid):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        try:
            cursor=max(0,int(websocket.query_params.get("after",0)))
        except ValueError:
            await websocket.close(code=1008)
            return
        previous=None
        try:
            while True:
                # Durable DB-backed stream: no lost events even after WebSocket reconnect.
                run=store.get(rid)
                events=store.events(rid,cursor)
                if events:
                    cursor=events[-1]["seq"]
                if events or run["updated_at"]!=previous:
                    await websocket.send_json({"run":run,"events":events,"cursor":cursor})
                    previous=run["updated_at"]
                try:
                    message=await asyncio.wait_for(websocket.receive(),timeout=.5)
                    if message["type"]=="websocket.disconnect":
                        return
                except asyncio.TimeoutError:
                    pass
        except (WebSocketDisconnect,RuntimeError):
            pass
    return app

app=create_app()
