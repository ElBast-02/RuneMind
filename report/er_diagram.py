"""Draw the ER diagram of a migrated database, so that it always matches the real tables.

python report/er_diagram.py DATABASE_URL | dot -Tpdf -o report/figures/er-diagram.pdf
"""

import sys

from sqlalchemy import create_engine, inspect

# These tables stand left of "users", which keeps the diagram wide enough for one page.
LEFT_OF_USERS = {"login_sessions", "password_resets", "verification_challenges", "activity_events"}


def column_type(column):
    name = str(column["type"]).lower()
    if getattr(column["type"], "timezone", False):
        name = "timestamptz"
    return name + ("?" if column["nullable"] else "")


def table_node(name, columns, primary, foreign):
    rows = ""
    for column in columns:
        field = column["name"]
        label = f"<B>{field}</B>" if field in primary else field
        keys = " ".join(key for key, fields in (("PK", primary), ("FK", foreign)) if field in fields) or " "
        rows += (f'<TR><TD ALIGN="LEFT">{label}</TD>'
                 f'<TD ALIGN="LEFT"><FONT COLOR="#666666">{column_type(column)}</FONT></TD>'
                 f'<TD ALIGN="LEFT"><FONT COLOR="#8a1c1c">{keys}</FONT></TD></TR>')
    return (f'{name}[label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="2" COLOR="#333333">'
            f'<TR><TD COLSPAN="3" BGCOLOR="#e8dfd0"><B>{name}</B></TD></TR>{rows}</TABLE>>];')


def relation(table, key, primary, nullable):
    """Crow's foot marks: one or many children, and an optional or required parent."""
    columns = key["constrained_columns"]
    if set(columns) == primary or table == "active_characters":
        child = "teeodot"  # zero or one
    elif table == "boss_assessment_parts":
        child = "crowtee"  # one or more
    else:
        child = "crowodot"  # zero or more
    parent = "teeodot" if nullable[columns[0]] else "teetee"
    if table in LEFT_OF_USERS:
        return f'{table}->{key["referred_table"]}[arrowtail={child} arrowhead={parent}];'
    return f'{key["referred_table"]}->{table}[arrowtail={parent} arrowhead={child}];'


def main(url):
    database = inspect(create_engine(url))
    print('digraph RuneMind{graph[rankdir=LR nodesep=.28 ranksep=.75 margin=0 pad=.05];'
          'node[shape=plain fontname="Helvetica" fontsize=10];edge[dir=both color="#555555" arrowsize=.8];')
    for table in sorted(database.get_table_names()):
        columns = database.get_columns(table)
        primary = set(database.get_pk_constraint(table)["constrained_columns"])
        keys = database.get_foreign_keys(table)
        foreign = {field for key in keys for field in key["constrained_columns"]}
        nullable = {column["name"]: column["nullable"] for column in columns}
        print(table_node(table, columns, primary, foreign))
        for key in keys:
            print(relation(table, key, primary, nullable))
    print("}")


if __name__ == "__main__":
    main(sys.argv[1])
