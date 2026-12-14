"""Compiled LangGraph StateGraph for AskDB's self-correcting NL-to-SQL loop."""

from django.conf import settings
from langgraph.graph import END, START, StateGraph

from copilot.agent.nodes import (
    execute_sql,
    generate_sql,
    retrieve_context,
    summarize_answer,
    validate_sql,
)
from copilot.agent.state import SQLAgentState


def _route_after_generate(state: SQLAgentState) -> str:
    if state.get("blocked"):
        return "summarize_answer"
    return "validate_sql"


def _route_after_validate(state: SQLAgentState) -> str:
    if state.get("blocked"):
        return "summarize_answer"
    if state.get("error"):
        if state["retries"] < settings.MAX_SQL_RETRIES:
            return "generate_sql"
        return "summarize_answer"
    return "execute_sql"


def _route_after_execute(state: SQLAgentState) -> str:
    if state.get("error") and state["retries"] < settings.MAX_SQL_RETRIES:
        return "generate_sql"
    return "summarize_answer"


def build_sql_agent():
    """Assemble and compile the 5-node self-correcting LangGraph workflow."""
    graph = StateGraph(SQLAgentState)

    graph.add_node("retrieve_context", retrieve_context)
    graph.add_node("generate_sql", generate_sql)
    graph.add_node("validate_sql", validate_sql)
    graph.add_node("execute_sql", execute_sql)
    graph.add_node("summarize_answer", summarize_answer)

    graph.add_edge(START, "retrieve_context")
    graph.add_edge("retrieve_context", "generate_sql")
    graph.add_conditional_edges(
        "generate_sql",
        _route_after_generate,
        {"summarize_answer": "summarize_answer", "validate_sql": "validate_sql"},
    )
    graph.add_conditional_edges(
        "validate_sql",
        _route_after_validate,
        {
            "execute_sql": "execute_sql",
            "generate_sql": "generate_sql",
            "summarize_answer": "summarize_answer",
        },
    )
    graph.add_conditional_edges(
        "execute_sql",
        _route_after_execute,
        {"generate_sql": "generate_sql", "summarize_answer": "summarize_answer"},
    )
    graph.add_edge("summarize_answer", END)

    return graph.compile()


# Single compiled graph instance reused across requests
sql_agent_graph = build_sql_agent()


def run_sql_agent(question: str) -> SQLAgentState:
    """Run the full NL-to-SQL agent for a user question and return the final state."""
    initial_state: SQLAgentState = {
        "question": question,
        "retrieved_schema": [],
        "few_shot_examples": [],
        "sql": "",
        "explanation": "",
        "blocked": False,
        "block_reason": None,
        "rows": [],
        "error": None,
        "retries": 0,
        "answer": "",
    }
    return sql_agent_graph.invoke(initial_state)
