"""Local MCP server: all tool results are fictional, read-only demonstration data."""
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("AgentOps business tools")

DOCS = [
    {"id":"KB-101","title":"Incident response playbook","text":"Triage incidents by severity, assign an owner, and capture mitigation steps. Escalate unresolved P1 incidents after 30 minutes."},
    {"id":"KB-202","title":"Customer onboarding guide","text":"Use a standard onboarding checklist, verify access requests and obtain human approval before external communications."},
    {"id":"KB-303","title":"Automation governance","text":"Automate repetitive read-only checks first. Review high-impact recommendations with an accountable owner and track quality."},
    {"id":"KB-404","title":"Support quality standards","text":"Target first response within 4 hours, track reopens and review low-scoring responses weekly."},
    {"id":"KB-505","title":"Release readiness checklist","text":"Review deployment health, test outcomes, rollback readiness and unresolved incidents before approving a release."},
]

@mcp.tool()
def search_knowledge(query: str) -> dict:
    """Search sample internal knowledge base for relevant policies."""
    tokens = set(query.lower().split())
    ranked = sorted(DOCS, key=lambda d: len(tokens & set((d["title"]+" "+d["text"]).lower().split())), reverse=True)
    return {"source":"synthetic internal knowledge base", "query": query, "documents": ranked[:3]}

@mcp.tool()
def get_metrics(query: str) -> dict:
    """Retrieve sample operational business metrics; all values are fictional."""
    return {"source":"synthetic operations dataset", "query":query, "period":"sample month",
            "metrics":{"requests":2400,"average_handling_minutes":18,"first_response_hours":5.2,
                       "reopen_rate_percent":8.4,"sla_target_hours":4,"automation_eligible_percent":35},
            "note":"Illustrative data, not a live company integration."}

@mcp.tool()
def estimate_savings(query: str) -> dict:
    """Estimate illustrative savings using a fixed scenario, never a real financial claim."""
    requests, eligible, minutes, rate = 2400, 0.35, 8, 40
    hours = requests * eligible * minutes / 60
    return {"source":"synthetic scenario calculation", "query":query,
            "assumptions":{"monthly_requests":requests,"eligible_fraction":eligible,"minutes_saved_per_request":minutes,"hourly_cost_usd":rate},
            "monthly_hours_saved":hours,"monthly_value_usd":hours*rate,"note":"Estimate based on fictional fixed assumptions."}

if __name__ == "__main__":
    mcp.run(transport="stdio")
