"""Markdown output."""


def table(rows, prefix=""):
    """A Markdown table: rows[0] is the header, every row has as many cells
    (already escaped); prefix starts each line ("> " in a quote)."""
    return "\n".join([prefix + "| " + " | ".join(rows[0]) + " |", prefix + "|" + "---|" * len(rows[0])]
                     + [prefix + "| " + " | ".join(r) + " |" for r in rows[1:]])
