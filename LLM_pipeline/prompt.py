import re
from pathlib import Path


_TEMPLATE = Path(__file__).with_name("prompts") / "generic-v1.txt"
_QUOTED_OR_COMMENT = re.compile(r'''"(?:[^"]|"")*"|'(?:[^']|'')*'|--[^\r\n]*|/\*''')
_BLOCK_DELIMITER = re.compile(r"/\*|\*/")


def build_prompt(schema_sql: str, original_sql: str) -> str:
    return _TEMPLATE.read_text(encoding="utf-8").format(
        schema_sql=_strip_comments(schema_sql), original_sql=_strip_comments(original_sql)
    ).strip()


def _strip_comments(sql: str) -> str:
    parts = []
    position = 0
    while match := _QUOTED_OR_COMMENT.search(sql, position):
        parts.append(sql[position:match.start()])
        token = match.group()
        position = match.end()
        if token == "/*":
            depth = 1
            for delimiter in _BLOCK_DELIMITER.finditer(sql, position):
                depth += 1 if delimiter.group() == "/*" else -1
                if depth == 0:
                    position = delimiter.end()
                    break
            else:
                position = len(sql)
            parts.append(" ")
        elif not token.startswith("--"):
            parts.append(token)
    parts.append(sql[position:])
    return "".join(parts).strip()


def extract_candidate(raw_response: str) -> str | None:
    text = raw_response.strip()
    if text.startswith("```"):
        opening, *body = text.splitlines()
        if opening.strip().lower() not in {"```", "```sql"} or not body:
            return None
        *sql, closing = body
        if closing.strip() != "```" or any(line.lstrip().startswith("```") for line in sql):
            return None
        text = "\n".join(sql).strip()
    return text or None
