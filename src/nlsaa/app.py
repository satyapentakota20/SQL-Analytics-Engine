import time
from nlsaa.paths import (
    get_heartbeat_path,
    get_session_db_path,
    get_workspace_dir,
    load_app_config,
)


def _touch_heartbeat() -> None:
    hb_path = get_heartbeat_path()
    payload = {
        "last_seen": time.time(),
        "active": True,
    }
    hb_path.write_text(json.dumps(payload), encoding="utf-8")

from io import StringIO
from pathlib import Path
import sqlite3
import pandas as pd
import streamlit as st
from nlsaa.charts import render_dynamic_chart
from nlsaa.graph_agent import build_analytics_graph
from nlsaa.ingestion import get_schema_context, load_excel_to_sqlite
from nlsaa.paths import get_session_db_path, get_workspace_dir, load_app_config


def _get_table_stats(sqlite_path: str) -> list[tuple[str, int, int]]:
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        cursor = conn.cursor()
        tables = cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
        ).fetchall()
        stats: list[tuple[str, int, int]] = []
        for (table_name,) in tables:
            row_count = cursor.execute(f'SELECT COUNT(*) FROM "{table_name}";').fetchone()[0]
            col_count = len(cursor.execute(f'PRAGMA table_info("{table_name}");').fetchall())
            stats.append((table_name, row_count, col_count))
        return stats
    finally:
        conn.close()


def _get_table_preview(sqlite_path: str, table_name: str, max_rows: int, max_cols: int) -> pd.DataFrame:
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        cols_info = conn.execute(f'PRAGMA table_info("{table_name}");').fetchall()
        selected_cols = [c[1] for c in cols_info[:max_cols]]
        if not selected_cols:
            return pd.DataFrame()
        col_list = ", ".join(f'"{c}"' for c in selected_cols)
        query = f'SELECT {col_list} FROM "{table_name}" LIMIT {int(max_rows)};'
        return pd.read_sql_query(query, conn)
    finally:
        conn.close()


st.set_page_config(
    page_title="SQL Analytics Agent",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
    }
    .stTextArea textarea {
        font-size: 0.98rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

app_config = load_app_config()
default_model = str(app_config.get("model_name") or "qwen3.5:9b")

if "active_db_path" not in st.session_state:
    st.session_state.active_db_path = None
if "loaded_upload_token" not in st.session_state:
    st.session_state.loaded_upload_token = None
if "last_result" not in st.session_state:
    st.session_state.last_result = None

st.title("SQL Analytics Agent")
st.caption("Local natural-language querying with read-only SQLite execution and dynamic visualizations.")

workspace_dir = get_workspace_dir()
session_db_path = str(get_session_db_path())

with st.sidebar:
    with st.expander("Data & Model", expanded=True):
        model_name = st.text_input("Local Model", value=default_model)
        source_mode = st.radio("Source Type", ["Upload Excel (.xlsx)", "Connect SQLite File"])

        if source_mode == "Upload Excel (.xlsx)":
            uploaded_file = st.file_uploader("Workbook (.xlsx)", type=["xlsx"])
            if uploaded_file is not None:
                upload_token = f"{uploaded_file.name}:{uploaded_file.size}"
                if st.session_state.loaded_upload_token != upload_token:
                    excel_file_path = workspace_dir / uploaded_file.name
                    excel_file_path.write_bytes(uploaded_file.getbuffer())
                    db_file = Path(session_db_path)
                    if db_file.exists():
                        db_file.unlink()
                    loaded_tables = load_excel_to_sqlite(str(excel_file_path), session_db_path)
                    st.session_state.active_db_path = session_db_path
                    st.session_state.loaded_upload_token = upload_token
                    st.session_state.last_result = None
                    st.success(f"Indexed {len(loaded_tables)} table(s)")
        else:
            db_input_path = st.text_input("SQLite Path", value="")
            connect_clicked = st.button("Load SQLite File")
            if connect_clicked and db_input_path.strip():
                resolved = Path(db_input_path.strip())
                if resolved.exists():
                    st.session_state.active_db_path = str(resolved)
                    st.session_state.last_result = None
                    st.success("Connected SQLite database")
                else:
                    st.error("SQLite file path not found")

    if st.session_state.active_db_path and Path(st.session_state.active_db_path).exists():
        st.divider()
        st.caption("Active Database")
        st.code(st.session_state.active_db_path, language="text")

active_db = st.session_state.active_db_path

if active_db and Path(active_db).exists():
    table_stats = _get_table_stats(active_db)
    total_rows = sum(r for _, r, _ in table_stats)
    schema_text = get_schema_context(active_db)

    m1, m2, m3 = st.columns(3)
    m1.metric("Tables", len(table_stats))
    m2.metric("Total Rows", f"{total_rows:,}")
    m3.metric("Model", model_name.strip() or default_model)

    if table_stats:
        with st.expander("Database Preview", expanded=False):
            table_names = [name for name, _, _ in table_stats]
            stats_map = {name: (rows, cols) for name, rows, cols in table_stats}

            c_sel, c_rows, c_cols = st.columns([2, 1, 1])
            with c_sel:
                selected_table = st.selectbox("Table", table_names, key="preview_table")
            avail_rows, avail_cols = stats_map[selected_table]
            default_r = min(5, max(1, avail_rows))
            default_c = min(5, max(1, avail_cols))

            with c_rows:
                preview_rows = st.number_input(
                    "Rows",
                    min_value=1,
                    max_value=max(1, avail_rows),
                    value=default_r,
                    step=1,
                    key="preview_rows",
                )
            with c_cols:
                preview_cols = st.number_input(
                    "Columns",
                    min_value=1,
                    max_value=max(1, avail_cols),
                    value=default_c,
                    step=1,
                    key="preview_cols",
                )

            preview_df = _get_table_preview(
                active_db,
                selected_table,
                max_rows=int(preview_rows),
                max_cols=int(preview_cols),
            )
            st.caption(
                f"Showing {len(preview_df)} of {avail_rows} rows and {len(preview_df.columns)} of {avail_cols} columns"
            )
            st.dataframe(preview_df, use_container_width=True)

    st.subheader("Ask a Question")
    question = st.text_area(
        "Analytical Question",
        placeholder="Ask about totals, averages, trends, rankings, or filtered records...",
        height=90,
        label_visibility="collapsed",
    )
    run_clicked = st.button("Run Analysis", type="primary")

    if run_clicked and question.strip():
        graph = build_analytics_graph()
        initial_state = {
            "question": question.strip(),
            "schema_context": schema_text,
            "sqlite_path": active_db,
            "model_name": model_name.strip() or default_model,
            "sql_query": "",
            "error_message": "",
            "attempts": 0,
            "max_attempts": 1,
            "rows_json": "[]",
            "columns": [],
            "summary": "",
            "chart_type": "table",
        }

        with st.spinner("Running query and generating summary..."):
            st.session_state.last_result = graph.invoke(initial_state)

    result = st.session_state.last_result
    if result is not None:
        if result.get("error_message"):
            st.error(result["error_message"])
            if result.get("sql_query"):
                with st.expander("Attempted SQL", expanded=True):
                    st.code(result["sql_query"], language="sql")
        else:
            rows = pd.read_json(StringIO(result.get("rows_json", "[]")))
            numeric_cols = rows.select_dtypes(include="number").columns.tolist()
            all_cols = list(rows.columns)

            tab_overview, tab_table, tab_sql = st.tabs(["Overview", "Data Table", "SQL Query"])

            with tab_overview:
                st.markdown("### Key Findings")
                st.write(result.get("summary", ""))

                st.markdown("### Graph")
                if not rows.empty and len(all_cols) >= 2 and numeric_cols:
                    default_chart = result.get("chart_type", "bar")
                    chart_options = ["bar", "line"]
                    default_idx = chart_options.index(default_chart) if default_chart in chart_options else 0

                    with st.expander("Edit Graph", expanded=False):
                        g1, g2 = st.columns(2)
                        with g1:
                            chosen_type = st.selectbox("Graph Type", chart_options, index=default_idx)
                            chosen_primary = st.selectbox("Category / Series", all_cols, index=0)
                            chosen_primary_scale = st.selectbox(
                                "Category Scale",
                                ["linear", "log"],
                                index=0,
                            )
                        with g2:
                            chosen_metric = st.selectbox("Value Metric", numeric_cols, index=0)
                            chosen_metric_scale = st.selectbox(
                                "Value Scale",
                                ["linear", "log"],
                                index=0,
                            )

                    fig = render_dynamic_chart(
                        rows,
                        chart_type=chosen_type,
                        primary_field=chosen_primary,
                        metric_field=chosen_metric,
                        primary_scale=chosen_primary_scale,
                        metric_scale=chosen_metric_scale,
                    )
                    if fig is not None:
                        st.plotly_chart(fig, use_container_width=True)
                    else:
                        st.info("No positive numeric values available for the selected scale.")
                elif rows.empty:
                    st.info("No matching rows returned.")
                else:
                    st.info("Numeric columns are required to plot a graph.")

            with tab_table:
                st.caption(f"{len(rows)} row(s) returned")
                st.dataframe(rows, use_container_width=True)

            with tab_sql:
                st.code(result.get("sql_query", ""), language="sql")
