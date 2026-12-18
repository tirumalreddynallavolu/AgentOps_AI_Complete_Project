"""Offline evaluation harness against the running local API. Demo by default."""
import argparse
import json
import time
from pathlib import Path
import httpx

CASES = [
    {"goal":"Analyze support operations metrics and automation savings","tools":["search_knowledge","get_metrics","estimate_savings"]},
    {"goal":"Review customer onboarding policy checklist","tools":["search_knowledge"]},
    {"goal":"Review release readiness and operational performance","tools":["search_knowledge","get_metrics"]},
    {"goal":"Evaluate automation cost savings and efficiency","tools":["search_knowledge","estimate_savings"]},
    {"goal":"Summarize the incident response playbook","tools":["search_knowledge"]},
]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--base-url",default="http://localhost:8000")
    parser.add_argument("--mode",choices=["demo","live"],default="demo")
    parser.add_argument("--output",default="evaluation-results.json")
    args=parser.parse_args()
    results=[]
    # Separate workspace per execution avoids memory influencing benchmarks.
    workspace="benchmark-"+str(int(time.time()))
    with httpx.Client(base_url=args.base_url,timeout=15,trust_env=False) as client:
        for index,case in enumerate(CASES):
            started=time.monotonic()
            res=client.post("/api/runs",json={"goal":case["goal"],"workspace":workspace+"-"+str(index),"require_approval":False,"mode":args.mode})
            res.raise_for_status()
            rid=res.json()["id"]
            deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                run=client.get("/api/runs/"+rid).json()
                if run["status"] in {"completed","needs_review","failed","interrupted","rejected"}:
                    break
                time.sleep(.5)
            tools={s["tool"] for s in (run.get("plan") or {}).get("steps",[])}
            score=(run.get("evaluation") or {}).get("score")
            result={"goal":case["goal"],"run_id":rid,"status":run["status"],"score":score,
                    "required_tools_present":set(case["tools"]).issubset(tools),"actual_tools":sorted(tools),
                    "all_tool_calls_succeeded":bool(run.get("results")) and all(r["ok"] for r in run["results"]),
                    "duration_seconds":round(time.monotonic()-started,2)}
            result["passed"]=result["status"]=="completed" and result["required_tools_present"] and result["all_tool_calls_succeeded"] and (score or 0)>=80
            results.append(result)
            print(f"{'PASS' if result['passed'] else 'FAIL'} | {result['goal']} | score={score}")
    report={"mode":args.mode,"cases":len(results),"passed":sum(r["passed"] for r in results),
            "note":"Scores are rubric or model judgments; synthetic cases do not measure production accuracy.","results":results}
    Path(args.output).write_text(json.dumps(report,indent=2))
    print(f"Wrote {args.output}")
    if report["passed"]!=report["cases"]:
        raise SystemExit(1)

if __name__=="__main__":
    main()
