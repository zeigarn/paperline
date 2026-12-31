"""Writes the entity-relationship diagram in docs/database.md from the models.

python tools/draw_schema.py          updates the document
python tools/draw_schema.py --check  fails if the document is not up to date
"""

import argparse
from pathlib import Path

from sqlalchemy import Column, ForeignKeyConstraint, Table, UniqueConstraint

from paperline.persistence.models import Base

DOCUMENT = Path(__file__).parents[2] / "docs" / "database.md"
BEGIN, END = "<!-- diagram: begin -->", "<!-- diagram: end -->"
TYPES = {"TEXT": "text", "UUID": "uuid", "JSONB": "jsonb", "BOOLEAN": "bool", "INTEGER": "int",
         "BIGINT": "bigint", "DATETIME": "timestamptz", "BYTEA": "bytea", "BLOB": "bytea"}  # fmt: skip


def unique_columns(table: Table) -> set[str]:
    """Columns that are unique on their own."""
    return {
        next(iter(item.columns)).name
        for item in table.constraints
        if isinstance(item, UniqueConstraint) and len(item.columns) == 1
    }


def describe(table: Table, column: Column[object]) -> str:
    keys = []
    if column.primary_key:
        keys.append("PK")
    if column.foreign_keys:
        keys.append("FK")
    if column.name in unique_columns(table) and not column.primary_key:
        keys.append("UK")
    kind = TYPES[str(column.type).split("(")[0]]
    note = '"can be empty"' if column.nullable else ""
    return " ".join(part for part in ("    ", kind, column.name, ", ".join(keys), note) if part)


def relation(table: Table, key: ForeignKeyConstraint) -> str:
    columns = list(key.columns)
    parent = "|o" if any(column.nullable for column in columns) else "||"
    single = len(columns) == 1 and (
        columns[0].name in unique_columns(table)
        or len(table.primary_key) == 1 == columns[0].primary_key
    )
    child = "o|" if single else "o{"
    return f'  {key.referred_table.name} {parent}--{child} {table.name} : "{columns[-1].name}"'


def draw() -> str:
    lines = ["```mermaid", "erDiagram"]
    tables = sorted(Base.metadata.tables.values(), key=lambda table: table.name)
    for table in tables:
        keys = sorted(table.foreign_key_constraints, key=lambda key: str(key.name))
        lines += [relation(table, key) for key in keys]
    for table in tables:
        lines += [
            f"  {table.name} {{",
            *(describe(table, column) for column in table.columns),
            "  }",
        ]
    return "\n".join([*lines, "```"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    text = DOCUMENT.read_text(encoding="utf-8")
    before, rest = text.split(BEGIN)
    _, after = rest.split(END)
    updated = f"{before}{BEGIN}\n\n{draw()}\n\n{END}{after}"
    if check and updated != text:
        raise SystemExit("docs/database.md is not up to date. Run: python tools/draw_schema.py")
    if not check:
        DOCUMENT.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
