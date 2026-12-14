"""Shared state schema passed between nodes in the LangGraph SQL agent."""

from typing import TypedDict


class SQLAgentState(TypedDict):
    # User input
    question: str

    # Step 1 (RAG): retrieved table schemas and few-shot SQL examples
    retrieved_schema: list[str]
    few_shot_examples: list[str]

    # Step 2 & 3 (Generate + Validate): SQL draft and guardrail status
    sql: str
    explanation: str
    blocked: bool
    block_reason: str | None

    # Step 4 (Execute + Self-Heal): query rows, database error, and retry counter
    rows: list[dict]
    error: str | None
    retries: int

    # Step 5 (Summarize): final plain-English response
    answer: str
