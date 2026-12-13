import re
import sqlite3
import pandas as pd


SUMMARY_MARKERS = (
    "total enrollment",
    "overall average",
    "grand total",
    "subtotal",
    "sub total",
    "summary",
    "student profile & attendance",
)


def sanitize_identifier(name: str) -> str:
    cleaned = re.sub(r"[^0-9a-zA-Z_]", "_", name.strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        cleaned = "table_data"
    if cleaned[0].isdigit():
        cleaned = f"t_{cleaned}"
    return cleaned.lower()


def _is_summary_or_banner_text(text: str) -> bool:
    lowered = " ".join(text.lower().split())
    if len(lowered) > 85:
        return True
    return any(marker in lowered for marker in SUMMARY_MARKERS)


def _detect_header_row(raw_df: pd.DataFrame) -> int:
    max_scan = min(len(raw_df), 20)
    best_idx = 0
    best_score = -10**6
    for idx in range(max_scan):
        row = raw_df.iloc[idx]
        non_null = [str(v).strip() for v in row if pd.notna(v) and str(v).strip() != ""]
        if len(non_null) < 2:
            continue
        unique_strings = {v.lower() for v in non_null}
        non_numeric_count = sum(
            1 for v in unique_strings if not re.fullmatch(r"-?\d+(\.\d+)?", v)
        )
        penalty = sum(15 for v in unique_strings if _is_summary_or_banner_text(v))
        score = (len(unique_strings) * 2) + non_numeric_count - penalty
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def _clean_cell_value(val):
    if pd.isna(val):
        return None
    if isinstance(val, str):
        stripped = val.strip()
        return stripped if stripped != "" else None
    return val


def _coerce_numeric_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        non_null = out[col].dropna()
        if non_null.empty:
            continue
        if pd.api.types.is_numeric_dtype(non_null):
            continue
        cleaned_series = (
            non_null.astype(str)
            .str.replace(",", "", regex=False)
            .str.replace("%", "", regex=False)
            .str.strip()
        )
        numeric_series = pd.to_numeric(cleaned_series, errors="coerce")
        valid_ratio = numeric_series.notna().mean()
        if valid_ratio >= 0.8:
            full_cleaned = (
                out[col]
                .astype(str)
                .str.replace(",", "", regex=False)
                .str.replace("%", "", regex=False)
                .str.strip()
            )
            out[col] = pd.to_numeric(full_cleaned, errors="coerce")
    return out


def _normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    cleaned = df.map(_clean_cell_value).dropna(how="all").copy()
    if cleaned.empty:
        return cleaned

    seen: dict[str, int] = {}
    new_cols: list[str] = []
    for raw_col in cleaned.columns:
        col_label = str(raw_col) if raw_col is not None else "col"
        if _is_summary_or_banner_text(col_label):
            col_label = "column"
        base = sanitize_identifier(col_label)
        count = seen.get(base, 0) + 1
        seen[base] = count
        new_cols.append(base if count == 1 else f"{base}_{count}")
    cleaned.columns = new_cols
    cleaned = cleaned.dropna(axis=1, how="all")

    if cleaned.empty or len(cleaned.columns) == 0:
        return pd.DataFrame()

    first_col = cleaned.columns[0]
    keep_mask = []
    for _, row in cleaned.iterrows():
        first_val = row[first_col]
        first_str = str(first_val).strip() if first_val is not None else ""
        non_empty_cells = sum(1 for v in row if v is not None)
        if non_empty_cells < 2 and _is_summary_or_banner_text(first_str):
            keep_mask.append(False)
            continue
        if first_str and any(m in first_str.lower() for m in SUMMARY_MARKERS):
            keep_mask.append(False)
            continue
        keep_mask.append(True)

    cleaned = cleaned.loc[keep_mask].dropna(how="all").copy()
    cleaned = _coerce_numeric_columns(cleaned)
    return cleaned


def load_excel_to_sqlite(excel_path: str, sqlite_path: str) -> list[str]:
    workbook = pd.read_excel(excel_path, sheet_name=None, header=None, engine="openpyxl")
    loaded_tables: list[str] = []
    conn = sqlite3.connect(sqlite_path)
    try:
        for raw_sheet_name, raw_df in workbook.items():
            if raw_df is None or raw_df.empty:
                continue
            header_idx = _detect_header_row(raw_df)
            headers = raw_df.iloc[header_idx].tolist()
            data_df = raw_df.iloc[header_idx + 1 :].copy()
            data_df.columns = headers
            df = _normalize_dataframe(data_df)
            if df.empty:
                continue
            table_name = sanitize_identifier(str(raw_sheet_name))
            df.to_sql(name=table_name, con=conn, if_exists="replace", index=False)
            loaded_tables.append(table_name)
        conn.commit()
    finally:
        conn.close()
    return loaded_tables


def get_schema_context(sqlite_path: str) -> str:
    conn = sqlite3.connect(sqlite_path)
    try:
        cursor = conn.cursor()
        tables = cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
        ).fetchall()
        schema_parts: list[str] = []
        for (table_name,) in tables:
            columns = cursor.execute(f'PRAGMA table_info("{table_name}");').fetchall()
            col_names = [col[1] for col in columns]
            col_defs = ", ".join(f"{col[1]} ({col[2] or 'TEXT'})" for col in columns)
            row_count = cursor.execute(f'SELECT COUNT(*) FROM "{table_name}";').fetchone()[0]
            sample_lines: list[str] = []
            for col_name in col_names[:10]:
                vals = cursor.execute(
                    f'SELECT DISTINCT "{col_name}" FROM "{table_name}" WHERE "{col_name}" IS NOT NULL LIMIT 3;'
                ).fetchall()
                if vals:
                    formatted_vals = ", ".join(repr(str(v[0])[:35]) for v in vals)
                    sample_lines.append(f"  {col_name}: {formatted_vals}")
            block = f"Table {table_name} [{row_count} rows]: {col_defs}"
            if sample_lines:
                block += "\nValues:\n" + "\n".join(sample_lines)
            schema_parts.append(block)
        return "\n\n".join(schema_parts)
    finally:
        conn.close()
