import pandas as pd
import plotly.express as px


def render_dynamic_chart(
    df: pd.DataFrame,
    chart_type: str = "bar",
    primary_field: str | None = None,
    metric_field: str | None = None,
    primary_scale: str = "linear",
    metric_scale: str = "linear",
):
    if df.empty or len(df.columns) < 2:
        return None

    columns = list(df.columns)
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    if not numeric_cols:
        return None

    x_col = primary_field if primary_field in columns else columns[0]
    y_col = metric_field if metric_field in numeric_cols else numeric_cols[0]
    selected_type = chart_type.lower() if chart_type else "bar"
    if selected_type not in ("bar", "line"):
        selected_type = "bar"

    plot_df = df.copy()
    if metric_scale == "log":
        plot_df[y_col] = pd.to_numeric(plot_df[y_col], errors="coerce")
        plot_df = plot_df[plot_df[y_col] > 0]
    if primary_scale == "log" and pd.api.types.is_numeric_dtype(plot_df[x_col]):
        plot_df = plot_df[plot_df[x_col] > 0]

    if plot_df.empty:
        return None

    title_text = f"{metric_field or y_col} across {primary_field or x_col}"

    if selected_type == "line":
        fig = px.line(plot_df, x=x_col, y=y_col, title=title_text, markers=True)
    else:
        fig = px.bar(plot_df, x=x_col, y=y_col, title=title_text)

    if pd.api.types.is_numeric_dtype(plot_df[x_col]):
        fig.update_xaxes(type=primary_scale)
    fig.update_yaxes(type=metric_scale)

    fig.update_layout(
        margin=dict(l=20, r=20, t=48, b=20),
        hovermode="x unified" if selected_type == "line" else "closest",
    )
    return fig
