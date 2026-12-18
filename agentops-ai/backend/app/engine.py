"""LangGraph state machine. Approval is a durable application-level checkpoint."""
import asyncio
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from .models import Plan, Report
from .intelligence import Intelligence

class State(TypedDict, total=False):
    rid: str
    run: dict
    plan: dict
    memory: list
    approved: bool
    results: list
    report: dict
    evaluation: dict
    evaluations: list
    revision: int

class Engine:
    def __init__(self, settings, store, tools):
        self.store, self.tools = store, tools
        self.ai = Intelligence(settings)
        self.slots = asyncio.Semaphore(settings.max_concurrent_runs)
        graph = StateGraph(State)
        for name, node in [("planner",self.planner),("approval",self.approval),("executor",self.executor),
                           ("synthesizer",self.synthesizer),("evaluator",self.evaluator),("finalize",self.finalize)]:
            graph.add_node(name,node)
        graph.add_conditional_edges(START,lambda s:"executor" if s.get("approved") else "planner",
                                    {"executor":"executor","planner":"planner"})
        graph.add_conditional_edges("planner",lambda s:"approval" if s["run"]["require_approval"] else "executor",
                                    {"approval":"approval","executor":"executor"})
        graph.add_edge("approval",END)
        graph.add_edge("executor","synthesizer")
        graph.add_edge("synthesizer","evaluator")
        graph.add_conditional_edges("evaluator",self.route_evaluation,
                                    {"revise":"synthesizer","finish":"finalize"})
        graph.add_edge("finalize",END)
        self.graph = graph.compile()

    def transition(self, rid, stage, message, **patch):
        self.store.update(rid,{"stage":stage,**patch},event=(stage,"info",message,{}))

    async def planner(self,s: State):
        rid, run = s["rid"], s["run"]
        self.transition(rid,"planning","Planning agent started")
        memory = self.store.recall(run["workspace"],run["mode"])
        plan = await self.ai.plan(run,memory)
        if len(set(x.tool for x in plan.steps)) != len(plan.steps):
            raise ValueError("Planner selected duplicate tools")
        p = plan.model_dump()
        self.transition(rid,"planning",f"Plan created: {len(plan.steps)} independent tool step(s)",plan=p,memory_used=len(memory))
        return {"plan":p,"memory":memory}

    async def approval(self,s: State):
        self.transition(s["rid"],"approval","Plan saved. Awaiting human decision.",status="awaiting_approval",approval_memory=s["memory"])
        return {}

    async def executor(self,s: State):
        rid=s["rid"]
        steps=Plan.model_validate(s["plan"]).steps
        self.transition(rid,"execution",f"Executing {len(steps)} MCP tool step(s) concurrently")
        results=await self.tools.execute(rid,steps)
        self.transition(rid,"execution",f"{sum(r['ok'] for r in results)}/{len(results)} tools succeeded",results=results)
        return {"results":results,"revision":0,"evaluations":[]}

    async def synthesizer(self,s: State):
        rid=s["rid"]
        rev=s.get("revision",0)
        feedback=s.get("evaluation",{}).get("feedback","") if rev else ""
        self.transition(rid,"synthesis","Revising report using evaluator feedback" if rev else "Synthesis agent preparing report",revision=rev)
        report=await self.ai.synthesize(s["run"],s["results"],s.get("memory",[]),feedback)
        data=report.model_dump()
        self.transition(rid,"synthesis","Structured report generated",report=data)
        return {"report":data}

    async def evaluator(self,s: State):
        rid=s["rid"]
        method="llm-as-judge" if s["run"]["mode"]=="live" else "demo-rubric"
        self.transition(rid,"evaluation",f"Evaluation started ({method})")
        evaluated=await self.ai.evaluate(s["run"],Report.model_validate(s["report"]),s["results"])
        data={**evaluated.model_dump(),"score":evaluated.score,"method":method,"attempt":s.get("revision",0)+1}
        evaluations=[*s.get("evaluations",[]),data]
        low=data["score"]<80 and s.get("revision",0)<1
        rev=s.get("revision",0)+int(low)
        self.transition(rid,"evaluation",f"Quality score: {data['score']}/100"+(" — revision requested" if low else ""),evaluation=data,evaluations=evaluations,revision=rev)
        return {"evaluation":data,"evaluations":evaluations,"revision":rev}

    @staticmethod
    def route_evaluation(s: State):
        return "revise" if s["evaluation"]["score"]<80 and s["evaluation"]["attempt"]==1 else "finish"

    async def finalize(self,s: State):
        rid=s["rid"]
        status="completed" if s["evaluation"]["score"]>=80 and all(r["ok"] for r in s["results"]) else "needs_review"
        if status=="completed":
            self.store.remember(self.store.get(rid))
        self.transition(rid,"finished","Workflow completed" if status=="completed" else "Workflow needs human review",status=status)
        return {}

    async def run(self,rid):
        async with self.slots:
            run=self.store.update(rid,{"status":"running"},expected={"queued"},event=("system","info","Runner started",{}))
            if run is None:
                return
            try:
                approved=bool(run.get("approval") and run["approval"]["approve"] and run.get("plan"))
                initial: State={"rid":rid,"run":run,"approved":approved}
                if approved:
                    initial.update(plan=run["plan"],memory=run.get("approval_memory",[]))
                await self.graph.ainvoke(initial,config={"recursion_limit":20})
            except asyncio.CancelledError:
                self.store.update(rid,{"status":"interrupted","error":"Run interrupted by shutdown."},expected={"running"},event=("system","warning","Runner cancelled",{}))
                raise
            except Exception as exc:
                self.store.update(rid,{"status":"failed","stage":"failed","error":f"{type(exc).__name__}: workflow execution failed. Check API configuration and server logs."},
                                  event=("system","error",f"Workflow failed ({type(exc).__name__})",{}))
                import logging
                # Log only the exception type here; upstream exceptions may include user prompts or secrets.
                logging.getLogger(__name__).error("Run %s failed: %s",rid,type(exc).__name__)
