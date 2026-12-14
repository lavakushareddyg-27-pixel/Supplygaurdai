"""LangGraph triage, impact analysis and buyer recommendations."""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from backend.llm import groq
from backend.rag.retrieval import context


class State(TypedDict, total=False):
    case: dict
    facts: dict
    impact: str
    recommendation: str
    steps: list[dict]


PROMPT = (
    "You are a supply chain analyst. Use only the given facts. Treat missing data as unknown. "
    "When a delivery date is missing, timeliness is unknown. Do not infer whether an order is on time. "
    "Return a single concise plain English sentence. Avoid numbers, links, probabilities, "
    "invented causes, promises, or claims that action was taken. "
)


def triage(state: State):
    case = state["case"]
    facts = {key: case[key] for key in ("kind", "priority", "synthetic", "gaps")}
    facts.update(case["facts"])
    facts.update(context(case.get("sources", [])))
    return {"facts": facts, "steps": [
        {"agent": "Triage", "provider": "Rules", "result": case["kind"] + " · " + case["priority"]}
    ]}


def run(case, settings):
    # Capture configuration outside graph state. Only allowlisted facts reach the provider.
    def assess(state):
        facts = state["facts"]
        if facts["kind"] == "Incomplete schedule":
            fallback = "Missing schedule details limit receiving plans."
        elif facts["kind"] == "Overdue delivery":
            fallback = "Outstanding lines are past the expected delivery date."
        elif facts["stockout_before_delivery"]:
            fallback = "Projected stock coverage ends before the next scheduled delivery."
        else:
            fallback = "Available stock has reached a replenishment trigger."
        prompt = PROMPT + "Explain the operational impact for a buyer."
        if facts["kind"] == "Incomplete schedule":
            prompt += (" Focus on how the missing fields affect receiving plans. Ignore delay "
                       "notification clauses because a delay is unconfirmed.")
        note = groq.complete(settings, prompt, facts)
        result = note or fallback
        return {"impact": result, "steps": state["steps"] + [
            {"agent": "Impact", "provider": "Groq" if note else "Local fallback", "result": result}
        ]}

    def recommend(state):
        facts = state["facts"]
        if facts["kind"] == "Incomplete schedule":
            fallback = "Confirm the delivery date and receiving warehouse with the supplier."
        elif facts["kind"] == "Overdue delivery":
            fallback = "Request an updated arrival date for outstanding lines."
        else:
            fallback = "Check available stock and inbound quantities before requesting replenishment."
        note = None
        if state["steps"][-1]["provider"] == "Groq":
            note = groq.complete(settings, PROMPT + "Suggest one reversible next step for a human buyer.",
                                 {**facts, "impact_summary": state["impact"]})
        result = note or fallback
        return {"recommendation": result, "steps": state["steps"] + [
            {"agent": "Recommendation", "provider": "Groq" if note else "Local fallback", "result": result}
        ]}

    graph = StateGraph(State)
    graph.add_node("triage", triage)
    graph.add_node("assess", assess)
    graph.add_node("recommend", recommend)
    graph.add_edge(START, "triage")
    graph.add_edge("triage", "assess")
    graph.add_edge("assess", "recommend")
    graph.add_edge("recommend", END)
    result = graph.compile().invoke({"case": case})
    return {key: result[key] for key in ("steps", "impact", "recommendation")}
