import sqlite3
from typing import TypedDict
import pandas as pd
from langgraph.graph import END, START, StateGraph
from ollama import chat
from pydantic import BaseModel, Field, ValidationError
from validator import validate_readonly_sql


class SQLDraft(BaseModel):
    sql_query: str = Field(description="Single read-only SQLite SELECT statement")
    rationale: str = Field(description="Short one-line reason", max_length=240)


class AnalysisSummary(BaseModel):
    key_findings: str = Field(description="Concise analytical findings derived strictly from query results")
    recommended_chart: str = Field(description="One of: bar, line, scatter, table")


class AnalyticsState(TypedDict):
    question: str
    schema_context: str
    sqlite_path: str
    model_name: str
    sql_query: str
    error_message: str
    attempts: int
    max_attempts: int
    rows_json: str
    columns: list[str]
    summary: str
    chart_type: str


def generate_sql_node(state: AnalyticsState) -> dict:
    attempt = state.get("attempts", 0) + 1
    retry_feedback = ""
    if state.get("error_message"):
        retry_feedback = (
            f"\nPrevious error: {state['error_message']}\n"
            "Return a brief, valid single SELECT query using exact schema names."
        )

    system_prompt = (
        "You are a SQLite analyst. Output a single concise read-only SELECT query using exact table and column names. "
        "Keep rationale under 150 characters. Do not repeat clauses or lists unnecessarily. "
        "Cast numeric text columns with CAST(col AS REAL) for averages, sums, min/max, or numeric ordering. "
        "Never write INSERT, UPDATE, DELETE, DROP, ALTER, or PRAGMA. /no_think"
    )
    user_prompt = (
        f"Schema:\n{state['schema_context']}\n\n"
        f"Question: {state['question']}{retry_feedback}\n/no_think"
    )

    try:
        response = chat(
            model=state["model_name"],
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            format=SQLDraft.model_json_schema(),
            think=False,
            options={"temperature": 0, "num_ctx": 2048, "num_predict": 512},
        )
        raw_content = (response.message.content or "").strip()
        draft = SQLDraft.model_validate_json(raw_content)
        return {
            "sql_query": draft.sql_query.strip(),
            "attempts": attempt,
            "error_message": "",
        }
    except (ValidationError, ValueError, Exception) as exc:
        return {
            "sql_query": "",
            "attempts": attempt,
            "error_message": f"Invalid SQL JSON output: {exc}",
        }


def execute_sql_node(state: AnalyticsState) -> dict:
    if not state.get("sql_query"):
        return {"error_message": state.get("error_message") or "Empty SQL query"}

    is_valid, safe_sql, validation_error = validate_readonly_sql(state["sql_query"])
    if not is_valid:
        return {"error_message": validation_error}

    conn = sqlite3.connect(f"file:{state['sqlite_path']}?mode=ro", uri=True)
    try:
        df = pd.read_sql_query(safe_sql, conn)
        return {
            "sql_query": safe_sql,
            "rows_json": df.to_json(orient="records"),
            "columns": list(df.columns),
            "error_message": "",
        }
    except Exception as exc:
        return {"error_message": str(exc)}
    finally:
        conn.close()


def summarize_node(state: AnalyticsState) -> dict:
    system_prompt = (
        "Summarize the SQL result rows concisely using only values present in the rows. "
        "Set recommended_chart to 'bar', 'line', 'scatter', or 'table'. /no_think"
    )
    user_prompt = (
        f"Question: {state['question']}\n"
        f"SQL: {state['sql_query']}\n"
        f"Rows: {state['rows_json'][:2500]}\n/no_think"
    )

    try:
        response = chat(
            model=state["model_name"],
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            format=AnalysisSummary.model_json_schema(),
            think=False,
            options={"temperature": 0, "num_ctx": 2048, "num_predict": 384},
        )
        raw_content = (response.message.content or "").strip()
        parsed = AnalysisSummary.model_validate_json(raw_content)
        return {
            "summary": parsed.key_findings,
            "chart_type": parsed.recommended_chart,
        }
    except (ValidationError, ValueError, Exception):
        return {
            "summary": "Query executed; see result table below.",
            "chart_type": "table",
        }


def route_after_execution(state: AnalyticsState) -> str:
    if not state.get("error_message"):
        return "summarize"
    if state.get("attempts", 0) < state.get("max_attempts", 1):
        return "generate_sql"
    return END


def build_analytics_graph():
    builder = StateGraph(AnalyticsState)
    builder.add_node("generate_sql", generate_sql_node)
    builder.add_node("execute_sql", execute_sql_node)
    builder.add_node("summarize", summarize_node)

    builder.add_edge(START, "generate_sql")
    builder.add_edge("generate_sql", "execute_sql")
    builder.add_conditional_edges(
        "execute_sql",
        route_after_execution,
        {"summarize": "summarize", "generate_sql": "generate_sql", END: END},
    )
    builder.add_edge("summarize", END)
    return builder.compile()
