import asyncio
import time
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.models import Evaluation, ToolStep
from app.store import Store
from app.tools import MCPTools

def wait(client, rid, statuses, timeout=35):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        run=client.get(f"/api/runs/{rid}").json()
        if run["status"] in statuses:
            return run
        if run["status"]=="failed" and "failed" not in statuses:
            raise AssertionError(run)
        time.sleep(.1)
    raise AssertionError(f"Timed out: {run}")

def test_approval_workflow_real_mcp(tmp_path):
    app=create_app(Settings(database_url=f"sqlite:///{tmp_path/'db.sqlite'}"))
    with TestClient(app) as c:
        created=c.post("/api/runs",json={"goal":"Analyze operational support automation savings","workspace":"alpha","require_approval":True})
        assert created.status_code==201
        rid=created.json()["id"]
        run=wait(c,rid,{"awaiting_approval"})
        assert len(run["plan"]["steps"])==3 and run["results"]==[]
        assert c.post(f"/api/runs/{rid}/approval",json={"approve":True}).status_code==200
        assert c.post(f"/api/runs/{rid}/approval",json={"approve":True}).status_code==409
        run=wait(c,rid,{"completed","needs_review"})
        assert run["status"]=="completed",run
        assert all(r["ok"] for r in run["results"]),run
        assert run["evaluation"]["method"]=="demo-rubric"
        assert run["evaluation"]["score"]>=80
        assert run["report"]["sources"]
        assert c.get("/api/memory/alpha").json()[0]["run_id"]==rid
        events=c.get(f"/api/runs/{rid}/events").json()
        assert [e["seq"] for e in events]==sorted(e["seq"] for e in events)
        with c.websocket_connect(f"/ws/runs/{rid}") as websocket:
            packet=websocket.receive_json()
            assert packet["run"]["status"]=="completed"
            assert packet["events"]
        rid2=c.post("/api/runs",json={"goal":"Review the next release checklist","workspace":"alpha","require_approval":False}).json()["id"]
        assert wait(c,rid2,{"completed"})["memory_used"]==1

def test_reject_and_restart(tmp_path):
    settings=Settings(database_url=f"sqlite:///{tmp_path/'db.sqlite'}")
    with TestClient(create_app(settings)) as c:
        rid=c.post("/api/runs",json={"goal":"Review customer onboarding workflow"}).json()["id"]
        wait(c,rid,{"awaiting_approval"})
    with TestClient(create_app(settings)) as c:
        assert c.get(f"/api/runs/{rid}").json()["status"]=="awaiting_approval"
        assert c.post(f"/api/runs/{rid}/approval",json={"approve":False,"note":"Not ready"}).json()["status"]=="rejected"
        assert c.post(f"/api/runs/{rid}/retry").status_code==200
        wait(c,rid,{"awaiting_approval"})
        assert c.post(f"/api/runs/{rid}/approval",json={"approve":True}).status_code==200
        wait(c,rid,{"completed"})

def test_validation_and_live_disabled(tmp_path):
    with TestClient(create_app(Settings(database_url=f"sqlite:///{tmp_path/'db.sqlite'}"))) as c:
        assert c.post("/api/runs",json={"goal":"no"}).status_code==422
        assert c.post("/api/runs",json={"goal":"Analyze support","mode":"live"}).status_code==400
        assert c.get("/api/runs/no-such-run").status_code==404

def test_tool_retry(tmp_path):
    store=Store(f"sqlite:///{tmp_path/'db.sqlite'}")
    store.init()
    tool=MCPTools(Settings(),store)
    class Session:
        count=0
        async def call_tool(self,name,args):
            self.count+=1
            if self.count==1:
                raise TimeoutError()
            class Result:
                isError=False
                structuredContent={"test":"ok"}
            return Result()
    session=Session()
    result=asyncio.run(tool.execute_one("test",ToolStep(tool="get_metrics",query="test",rationale="test"),session))
    assert result["ok"] and session.count==2

def test_evaluation_revision(tmp_path):
    with TestClient(create_app(Settings(database_url=f"sqlite:///{tmp_path/'db.sqlite'}"))) as c:
        async def low(*args):
            return Evaluation(relevance=45,groundedness=50,completeness=40,clarity=70,feedback="Needs further support")
        c.app.state.engine.ai.evaluate=low
        rid=c.post("/api/runs",json={"goal":"Review a customer onboarding process","require_approval":False}).json()["id"]
        run=wait(c,rid,{"needs_review"})
        assert run["revision"]==1 and len(run["evaluations"])==2
