"""The summary of an article in Catala: the first bold sentence of its lead,
which the reference site of the law shows for the module.

The `implement` commands write a TODO in its place; `check` fails while a
file still holds it (or the older English placeholder "What this article
computes.").
"""

import re

from lib.paths import rel

TODO = "TODO résumé"
# What `implement` writes where the summary goes: the author replaces the
# whole bold sentence with one of their own (what the scopes give, from what).
PLACEHOLDER = f"**{TODO} : en une phrase, ce que donnent les champs et à partir de quoi.**"

_LEFT = re.compile(re.escape(TODO) + r"|What this (?:article|part) computes")


def placeholder_errors(paths):
    """"<file>:<line>: ..." for each line of the files that still holds a placeholder summary."""
    errors = []
    for p in paths:
        with open(p, encoding="utf-8") as h:
            for i, line in enumerate(h, 1):
                if _LEFT.search(line):
                    errors.append(f"{rel(p)}:{i}: placeholder summary left: write in bold one sentence"
                                  " of what the scopes give, and from what")
    return errors
