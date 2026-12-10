"""Local API and MCP transports for the same checkpointed service."""
from typing import Any

from fastapi import FastAPI, HTTPException
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel

from agent import action, model


class Intake(BaseModel):
    scenario: str = "ready"
    note: str = ""


class Review(BaseModel):
    reviewer: str


def query_case(case_id, question):
    state = action("show", case_id)
    terms = set(question.lower().split())
    documents = state.get("catalog", {}).get("definitions", {})
    ranked = sorted(documents, key=lambda key: -len(
        terms.intersection((key + " " + documents[key]["rule"]).lower().split())))
    references = [{"source": f"Collibra demo glossary/{key}", **documents[key]} for key in ranked]
    context = {"references": references, "quality": state.get("quality"),
               "campaign": state.get("campaign"), "brief": state.get("brief")}
    response = model("planner", "Answer only from the supplied synthetic case evidence. "
                     "Return JSON with answer and cite the source labels supplied.",
                     {"question": question[:1000], "context": context})
    answer = state.get("brief")
    if terms.intersection({"definition", "define", "glossary"}) and references:
        top = references[0]
        answer = f"{top['name']}: {top['rule']} [{top['source']}]"
    if state.get("campaign") and terms.intersection({"roi", "lift", "nps"}):
        campaign = state["campaign"]
        answer = (f"Synthetic campaign outcomes: {campaign['retention_lift_pp']} points of "
                  f"retention lift, {campaign['roi_pct']}% ROI, and NPS {campaign['nps']}.")
    return {"answer": response.get("answer", answer) if isinstance(response, dict) else answer,
            **context}


def create_app():
    app = FastAPI(title="Marketing Data Readiness Agent", version="1.0.0")

    def run(function, *args, **kwargs):
        try:
            return function(*args, **kwargs)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/cases", status_code=201)
    def start(body: Intake):
        return run(action, "start", scenario=body.scenario, note=body.note)

    @app.get("/cases/{case_id}")
    def show(case_id: str):
        return run(action, "show", case_id)

    @app.post("/cases/{case_id}/approve")
    def approve(case_id: str, body: Review):
        return run(action, "approve", case_id, reviewer=body.reviewer)

    @app.post("/cases/{case_id}/resume")
    def resume(case_id: str):
        return run(action, "resume", case_id)

    @app.get("/cases/{case_id}/ask")
    def ask(case_id: str, question: str):
        return run(query_case, case_id, question)

    return app


mcp = FastMCP("Marketing Data Readiness Agent v1")


@mcp.tool(structured_output=True)
def assess_retention(note: str, scenario: str = "ready") -> dict[str, Any]:
    """Assess a synthetic Customer 360 retention request."""
    return action("start", scenario=scenario, note=note)


@mcp.tool(structured_output=True)
def ask_case(case_id: str, question: str) -> dict[str, Any]:
    """Answer from the cited glossary, readiness checks and campaign results."""
    return query_case(case_id, question)


@mcp.tool(structured_output=True)
def resume_assessment(case_id: str) -> dict[str, Any]:
    """Resume a case from its last completed checkpoint."""
    return action("resume", case_id)


@mcp.resource("marketing://cases/{case_id}/context")
def case_context(case_id: str) -> dict[str, Any]:
    return action("show", case_id)


def mcp_main():
    mcp.run()
