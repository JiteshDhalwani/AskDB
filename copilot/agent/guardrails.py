"""SQL safety guardrails using sqlparse (first line of defense before the read-only DB role)."""

import re
from dataclasses import dataclass

import sqlparse
from sqlparse import tokens as T

# SQL keywords that mutate data, change schema, or execute side effects
FORBIDDEN_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "TRUNCATE",
    "CREATE",
    "REPLACE",
    "GRANT",
    "REVOKE",
    "COPY",
    "EXECUTE",
    "EXEC",
    "CALL",
    "DO",
    "SET",
    "RESET",
    "LOCK",
    "VACUUM",
    "MERGE",
    "INTO",
}

# Only allow querying the sample e-commerce tables; block internal/system tables
FORBIDDEN_TABLE_PREFIXES = (
    "auth_",
    "django_",
    "copilot_",
    "pg_",
    "information_schema",
)

# Simple regex to detect whether a top-level LIMIT clause is already present
_LIMIT_PATTERN = re.compile(r"\bLIMIT\s+\d+\b", re.IGNORECASE)


@dataclass
class ValidationResult:
    is_valid: bool
    sql: str
    error: str | None = None
    is_blocked: bool = False


def _strip_code_fences(raw_sql: str) -> str:
    """Remove accidental ```sql ... ``` markdown wrappers from LLM output."""
    cleaned = raw_sql.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def validate_and_prepare_sql(raw_sql: str, default_limit: int = 100) -> ValidationResult:
    """Validate that SQL is a single read-only SELECT query and enforce a LIMIT.

    Returns:
        ValidationResult with:
          - is_valid=True and cleaned SQL if safe to execute
          - is_blocked=True if the query attempts a write/DDL/private-table access
          - is_valid=False, is_blocked=False if it's merely empty or malformed
    """
    sql = _strip_code_fences(raw_sql)
    if not sql:
        return ValidationResult(
            is_valid=False,
            sql="",
            error="Generated SQL was empty.",
            is_blocked=False,
        )

    # Parse into statements and ignore empty trailing semicolons
    statements = [stmt for stmt in sqlparse.parse(sql) if stmt.value.strip().strip(";")]
    if len(statements) != 1:
        return ValidationResult(
            is_valid=False,
            sql=sql,
            error="Only a single SQL statement is allowed.",
            is_blocked=True,
        )

    statement = statements[0]

    # Walk all flattened tokens while skipping string literals and comments
    first_meaningful_word: str | None = None
    for token in statement.flatten():
        if token.is_whitespace or token.ttype in T.Comment:
            continue
        if token.ttype in T.String:
            continue

        upper_val = token.value.upper()
        if first_meaningful_word is None:
            first_meaningful_word = upper_val

        # Block any write/DDL/admin keyword anywhere in the statement (even inside CTEs)
        if upper_val in FORBIDDEN_KEYWORDS:
            return ValidationResult(
                is_valid=False,
                sql=sql,
                error=f"Forbidden SQL keyword detected: {upper_val}. Only read-only SELECT queries are permitted.",
                is_blocked=True,
            )

        # Block access to Django internal tables, copilot logs, or Postgres system catalogs
        lower_val = token.value.lower().strip('"')
        if any(lower_val.startswith(prefix) for prefix in FORBIDDEN_TABLE_PREFIXES):
            return ValidationResult(
                is_valid=False,
                sql=sql,
                error=f"Access to restricted table or schema '{lower_val}' is not permitted.",
                is_blocked=True,
            )

    if first_meaningful_word not in {"SELECT", "WITH"}:
        return ValidationResult(
            is_valid=False,
            sql=sql,
            error=f"Query must start with SELECT or WITH (got '{first_meaningful_word}').",
            is_blocked=True,
        )

    # Remove trailing semicolon and append a safe LIMIT if missing
    final_sql = statement.value.strip().rstrip(";").strip()
    if not _LIMIT_PATTERN.search(final_sql):
        final_sql = f"{final_sql} LIMIT {default_limit}"

    return ValidationResult(is_valid=True, sql=final_sql)
