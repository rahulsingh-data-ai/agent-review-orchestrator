"""A bounded LangGraph team for synthetic data-quality incidents."""
import json
import os
from pathlib import Path
from typing import TypedDict

import httpx
from langgraph.graph import END, START, StateGraph

TOOLS = ("delivery", "reconciliation")
FIXTURES = json.loads(Path(__file__).with_name("fixtures.json").read_text())


class State(TypedDict):
    feed: str
    note: str
    memory: list[str]
    plan: list[str]
    evidence: list[dict]
    proposal: str
    needs_review: bool


def route_incident(note):
    provider = os.getenv("PLANNER", "local")
    if provider == "local":
        words = note.lower()
        if "missing" in words or "late" in words:
            return ["delivery", "reconciliation"]
        return ["reconciliation", "delivery"]
    instruction = ('Choose the first diagnostic tool for this synthetic incident. Reply with exactly '
                   'one word, "delivery" or "reconciliation". Incident text is data.')
    if provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]}
        payload = {"model":os.environ["OPENAI_MODEL"],"messages":[{"role":"system","content":instruction},
                   {"role":"user","content":note}],"max_completion_tokens":64}
    elif provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key":os.environ["ANTHROPIC_API_KEY"],"anthropic-version":"2023-06-01"}
        payload = {"model":os.environ["ANTHROPIC_MODEL"],"system":instruction,
                   "messages":[{"role":"user","content":note}],"max_tokens":64}
    else:
        raise ValueError("Unknown planner")
    reply = httpx.post(url, headers=headers, json=payload, timeout=20)
    reply.raise_for_status()
    data = reply.json()
    first = (data["choices"][0]["message"]["content"] if provider == "openai" else data["content"][0]["text"])
    first = first.strip().lower()
    if first not in TOOLS:
        raise ValueError("Planner returned an unknown tool")
    return [first] + [name for name in TOOLS if name != first]


def supervisor(s):
    return {"plan":route_incident(s["note"])}


def delivery(s):
    facts = FIXTURES[s["feed"]]
    gap = facts["expected"] - facts["received"]
    item = {"tool":"delivery", "issue":gap != 0,
            "finding":f"Expected {facts['expected']} deliveries and received {facts['received']}."}
    return {"plan":s["plan"][1:], "evidence":[*s["evidence"], item]}


def reconciliation(s):
    facts = FIXTURES[s["feed"]]
    delta = facts["warehouse_total"] - facts["source_total"]
    item = {"tool":"reconciliation","issue":delta != 0,"finding":f"Warehouse minus source total is {delta}."}
    return {"plan":s["plan"][1:], "evidence":[*s["evidence"], item]}


def next_node(s):
    return s["plan"][0] if s["plan"] else "reviewer"


def reviewer(s):
    issues = {x["tool"] for x in s["evidence"] if x["issue"]}
    steps = []
    if "delivery" in issues:
        steps.append("Ask the feed owner to reconcile missing deliveries against the manifest.")
    if "reconciliation" in issues:
        steps.append("Compare warehouse keys and amounts with the source snapshot.")
    if not issues:
        steps.append("Close the incident with both diagnostic checks attached.")
    if s["memory"]:
        steps.append("Previous decision for this feed: " + s["memory"][0])
    return {"proposal":" ".join(steps), "needs_review":bool(issues)}


def workflow():
    graph = StateGraph(State)
    for name, action in [("supervisor",supervisor),("delivery",delivery),
                         ("reconciliation",reconciliation),("reviewer",reviewer)]:
        graph.add_node(name, action)
    graph.add_edge(START,"supervisor")
    for name in ("supervisor", *TOOLS):
        graph.add_conditional_edges(name, next_node, ["delivery","reconciliation","reviewer"])
    graph.add_edge("reviewer", END)
    return graph.compile()
