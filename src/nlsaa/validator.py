import sqlglot
from sqlglot import exp


FORBIDDEN_EXPRESSIONS = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Attach,
    exp.Detach,
    exp.Pragma,
    exp.Command,
)


def validate_readonly_sql(sql_query: str) -> tuple[bool, str, str]:
    cleaned_sql = sql_query.strip()
    if not cleaned_sql:
        return False, "", "Empty SQL query generated."
    try:
        parsed = sqlglot.parse_one(cleaned_sql, read="sqlite")
    except Exception as exc:
        return False, "", f"SQL parse error: {exc}"

    if not isinstance(parsed, exp.Select):
        return False, "", "Only SELECT queries are permitted."

    for forbidden in FORBIDDEN_EXPRESSIONS:
        if parsed.find(forbidden) is not None:
            return False, "", f"Disallowed SQL operation detected: {forbidden.__name__}."

    normalized_sql = parsed.sql(dialect="sqlite")
    return True, normalized_sql, ""
