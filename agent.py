"""Synthetic marketing readiness workflow shared by CLI, API and MCP."""
import argparse
import hashlib
import json
import os
import random
import re
import sqlite3
import urllib.request
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict

import great_expectations as gx
import pandas as pd
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy


CATALOG = {
    "customer": ("Customer 360", "DCOE steward", "One profile per governed customer ID."),
    "consent": ("Channel eligibility", "Privacy steward", "Only affirmative email consent qualifies."),
    "retention": ("Retention outcome", "BU Analytics", "Retention within 30 days of assignment."),
}
SOURCE_TABLES = {
    "Tealium EventStream": "events",
    "Zendesk": "tickets",
    "CallMiner": "calls",
    "Qualtrics": "surveys",
}


class State(TypedDict, total=False):
    scenario: str
    note: str
    intake: dict
    catalog: dict
    evidence_order: list
    evidence: dict
    profiles: list
    quality: list
    review_digest: str
    review: dict
    campaign: dict
    brief: str
    generation_mode: str


def model(role, instructions, payload):
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return None
    default = "gpt-4.1-nano" if role == "extractor" else "gpt-4.1"
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps({
            "model": os.getenv(f"MARKETING_{role.upper()}_MODEL", default),
            "instructions": instructions,
            "input": json.dumps(payload),
            "text": {"format": {"type": "json_object"}},
        }).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        result = json.load(response)
    return json.loads(next(
        item["text"] for message in result["output"] if message["type"] == "message"
        for item in message["content"] if item["type"] == "output_text"
    ))


def intake(state):
    proposed = model(
        "extractor", "Extract a business unit, objective, and launch timing as JSON fields "
        "business_unit, objective, timing. Use null for missing fields. This is a proposal.",
        state["note"],
    )
    return {"intake": {
        "use_case": "Customer 360 retention",
        "note": state["note"],
        "proposed_fields": proposed if proposed is not None else {
            "business_unit": None, "objective": "customer retention", "timing": None,
        },
        "required_fields": ["customer_id", "email_consent", "support_frequency", "call_theme"],
    }}


def plan(state):
    planned = model(
        "planner", "Choose the order for catalog and evidence tools. Return JSON with "
        "key tools containing both catalog and evidence exactly once. These tools are read-only.",
        state["intake"],
    )
    order = planned.get("tools", []) if isinstance(planned, dict) else []
    if order not in (["catalog", "evidence"], ["evidence", "catalog"]):
        order = ["catalog", "evidence"]
    return {"evidence_order": order}


def collect_catalog(_state):
    return {"catalog": {
        "mode": "synthetic Collibra adapter",
        "definitions": {key: dict(zip(("name", "owner", "rule"), row))
                        for key, row in CATALOG.items()},
        "lineage": {source: f"{table} → customer360 → audience → campaign"
                    for source, table in SOURCE_TABLES.items()},
        "access": {"profile": "demo analytics reader", "activation": "demo approval required"},
        "ai_inventory": ["retention readiness agent", "synthetic churn scoring model"],
    }}


def fixture(scenario):
    rng = random.Random(42)
    profiles = []
    for cid in range(1, 401):
        profiles.append({
            "id": cid,
            "email_consent": cid % 5 != 0,
            "visits": rng.randint(1, 12),
            "tickets": rng.randint(0, 5),
            "call_theme": rng.choice(["billing", "setup", "product", "none"]),
            "nps": rng.randint(0, 10),
        })
    return profiles, 91 if scenario == "blocked" else 98


def collect_evidence(state):
    profiles, matched = fixture(state["scenario"])
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            CREATE TABLE events (customer_id INTEGER, visits INTEGER, email_consent INTEGER);
            CREATE TABLE tickets (source_id INTEGER, customer_id INTEGER, count INTEGER);
            CREATE TABLE calls (customer_id INTEGER, theme TEXT);
            CREATE TABLE surveys (customer_id INTEGER, score INTEGER);
        """)
        db.executemany("INSERT INTO events VALUES (?, ?, ?)", [
            (p["id"], p["visits"], p["email_consent"]) for p in profiles])
        db.executemany("INSERT INTO tickets VALUES (?, ?, ?)", [
            (i, i if i <= matched else None, profiles[i - 1]["tickets"])
            for i in range(1, 101)])
        db.executemany("INSERT INTO calls VALUES (?, ?)", [
            (p["id"], p["call_theme"]) for p in profiles])
        db.executemany("INSERT INTO surveys VALUES (?, ?)", [
            (p["id"], p["nps"]) for p in profiles])
        counts = db.execute("""
            SELECT count(*), count(e.customer_id), count(e.email_consent), count(c.theme)
            FROM events e LEFT JOIN calls c USING (customer_id)
        """).fetchone()
        joined = db.execute("""
            SELECT e.customer_id, e.email_consent, e.visits, coalesce(t.count, 0), c.theme, s.score
            FROM events e JOIN calls c USING (customer_id) JOIN surveys s USING (customer_id)
            LEFT JOIN tickets t USING (customer_id) ORDER BY e.customer_id
        """).fetchall()
        match = db.execute("SELECT 100.0 * count(customer_id) / count(*) FROM tickets").fetchone()[0]
    fields = ("id", "email_consent", "visits", "tickets", "call_theme", "nps")
    profiles = [dict(zip(fields, row)) for row in joined]
    context = gx.get_context(mode="ephemeral")
    context.enable_analytics(False)
    source = context.data_sources.add_pandas("synthetic_profiles")
    batch = source.add_dataframe_asset("customer360").add_batch_definition_whole_dataframe(
        "snapshot"
    ).get_batch(batch_parameters={"dataframe": pd.DataFrame(profiles)})
    consent = batch.validate(gx.expectations.ExpectColumnValuesToNotBeNull(column="email_consent"))
    return {"profiles": profiles, "evidence": {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "profiles": counts[0], "support_match_pct": match,
        "consent_pct": 100 - consent.result["unexpected_percent"],
        "call_theme_pct": 100 * counts[3] / counts[0],
        "freshness_hours": 9 if state["scenario"] != "missing" else None,
    }}


def quality(state):
    evidence = state["evidence"]
    checks = [
        ("support_match_pct", 95, "minimum", "Zendesk → customer360", "IT ingestion"),
        ("consent_pct", 100, "minimum", "Great Expectations · Tealium → customer360", "Privacy steward"),
        ("call_theme_pct", 90, "minimum", "CallMiner → customer360", "CX Analytics"),
        ("freshness_hours", 24, "maximum", "Synthetic ingestion manifest", "IT ingestion"),
    ]
    results = []
    for field, threshold, direction, source, owner in checks:
        observed = evidence[field]
        passed = observed is not None and (
            observed >= threshold if direction == "minimum" else observed <= threshold)
        results.append({
            "metric": field, "threshold": threshold, "direction": direction,
            "observed": observed, "source": source, "owner": owner,
            "observed_at": evidence["observed_at"],
            "status": "pass" if passed else "missing" if observed is None else "blocked",
        })
    digest = hashlib.sha256(json.dumps(
        [state["scenario"], state["intake"], state["catalog"], results], sort_keys=True
    ).encode()).hexdigest()
    return {"quality": results, "review_digest": digest}


def campaign(state):
    profiles = state["profiles"]
    audience = []
    for p in profiles:
        support = p["tickets"]
        risk = 0.08 * support + 0.025 * (12 - p["visits"]) + 0.04 * (10 - p["nps"])
        if p["email_consent"] and risk >= 0.45:
            audience.append((p, risk))
    rng = random.Random(83)
    rng.shuffle(audience)
    groups = {"holdout": [], "treatment": []}
    assets = Counter()
    for i, (profile, risk) in enumerate(audience):
        group = "holdout" if i % 2 == 0 else "treatment"
        probability = 0.75 - risk * 0.45 + (0.12 if group == "treatment" else 0)
        groups[group].append(rng.random() < probability)
        if group == "treatment":
            assets["billing-help" if profile["call_theme"] == "billing" else "product-guide"] += 1
    rates = {key: sum(values) / len(values) for key, values in groups.items()}
    lift = rates["treatment"] - rates["holdout"]
    cost = len(groups["treatment"]) * 3
    incremental_value = lift * len(groups["treatment"]) * 150
    nps_scores = [p["nps"] for p in profiles]
    nps = 100 * (sum(x >= 9 for x in nps_scores) - sum(x <= 6 for x in nps_scores)) / len(nps_scores)
    return {"campaign": {
        "mode": "simulation",
        "journey": "30-day email retention",
        "measurement_window_days": 30,
        "eligible_audience": len(audience), "asset_counts": dict(assets),
        "roadmap_decision": "Review the pilot evidence with BU Analytics before expanding.",
        "group_sizes": {key: len(values) for key, values in groups.items()},
        "retention_rates": rates, "retention_lift_pp": round(lift * 100, 2),
        "nps": round(nps, 2), "cost": cost, "incremental_value": round(incremental_value, 2),
        "roi_pct": round((incremental_value - cost) / cost * 100, 2),
    }}


def brief(state):
    issues = [item for item in state["quality"] if item["status"] != "pass"]
    if state.get("campaign"):
        fallback = f"Approved simulation produced {state['campaign']['retention_lift_pp']} points of retention lift."
    elif issues:
        fallback = "Readiness is on hold. " + " ".join(
            f"{item['owner']}: verify {item['metric']} against {item['source']}." for item in issues
        )
    else:
        fallback = "All quality checks passed. The data owner can review and approve the simulation."
    generated = model(
        "planner",
        "Draft a concise decision brief in JSON key brief. Cite supplied source labels. "
        "Describe only supplied checks and outcomes. All evidence is synthetic.",
        {"fallback": fallback, "quality": state["quality"], "campaign": state.get("campaign")},
    )
    narrative = generated.get("brief") if isinstance(generated, dict) else None
    return {"brief": narrative if isinstance(narrative, str) else fallback,
            "generation_mode": "OpenAI Responses" if isinstance(narrative, str) else "offline template"}


def build_graph(checkpointer):
    graph = StateGraph(State)
    for node in (intake, plan, collect_catalog, collect_evidence, quality, campaign, brief):
        graph.add_node(node.__name__, node, retry_policy=RetryPolicy(max_attempts=3))
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "plan")
    graph.add_conditional_edges("plan", lambda s: "collect_" + s["evidence_order"][0],
                                ["collect_catalog", "collect_evidence"])
    graph.add_conditional_edges("collect_catalog", lambda s: "quality" if s.get("evidence")
                                else "collect_evidence", ["quality", "collect_evidence"])
    graph.add_conditional_edges("collect_evidence", lambda s: "quality" if s.get("catalog")
                                else "collect_catalog", ["quality", "collect_catalog"])
    graph.add_edge("quality", "brief")
    graph.add_edge("campaign", "brief")
    graph.add_edge("brief", END)
    return graph.compile(checkpointer=checkpointer)


def action(operation, case_id=None, scenario="ready", note="", reviewer=""):
    if scenario not in {"ready", "blocked", "missing"}:
        raise ValueError("Use ready, blocked, or missing.")
    if len(note) > 2000 or len(reviewer) > 120:
        raise ValueError("Intake note or reviewer exceeds the demo limit.")
    case_id = case_id or str(uuid.uuid4())
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", case_id):
        raise ValueError("Invalid case ID.")
    db = Path(os.getenv("MARKETING_DB", "marketing.sqlite"))
    config = {"configurable": {"thread_id": case_id}}
    with SqliteSaver.from_conn_string(str(db)) as saver:
        graph = build_graph(saver)
        snapshot = graph.get_state(config)
        if operation == "start":
            if snapshot.values:
                raise ValueError("Case already exists.")
            values = graph.invoke({"scenario": scenario, "note": note}, config)
        elif operation == "resume":
            if not snapshot.next:
                raise ValueError("No pending step.")
            values = graph.invoke(None, config)
        elif not snapshot.values:
            raise ValueError("Unknown case.")
        elif operation == "approve":
            if snapshot.next:
                raise ValueError("Resume the pending assessment first.")
            values = snapshot.values
            if values.get("campaign"):
                return {"case_id": case_id, **{k: v for k, v in values.items() if k != "profiles"}}
            if not reviewer.strip() or not values.get("quality") or any(
                    row["status"] != "pass" for row in values["quality"]):
                raise ValueError("Approval requires a reviewer and passing evidence.")
            # Schedule campaign using the same graph and checkpoint history.
            graph.update_state(config, {
                "review": {"reviewer": reviewer.strip(), "digest": values["review_digest"],
                           "scope": "synthetic campaign only"},
                **campaign(values),
            }, as_node="campaign")
            values = graph.invoke(None, config)
        elif operation == "show":
            values = snapshot.values
        else:
            raise ValueError("Unknown operation.")
    return {"case_id": case_id, **{key: val for key, val in values.items() if key != "profiles"}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["start", "show", "approve", "resume"])
    parser.add_argument("--case-id")
    parser.add_argument("--scenario", choices=["ready", "blocked", "missing"], default="ready")
    parser.add_argument("--note", default="Assess customer retention for the pilot BU")
    parser.add_argument("--reviewer", default="")
    args = vars(parser.parse_args())
    print(json.dumps(action(**args), indent=2))


if __name__ == "__main__":
    main()
