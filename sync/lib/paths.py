"""Where things are: the checkout of the law, these tools, and the source databases."""

import os

# sync/lib/paths.py -> the checkout of kledghq/law-tools.
TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _law_root():
    """The checkout of kledghq/law the tools work on: LAW_REPO, else the
    submodule law/ when it is checked out, else a folder law or kledg-law
    next to this checkout."""
    if os.environ.get("LAW_REPO"):
        return os.path.abspath(os.environ["LAW_REPO"])
    if os.path.isdir(os.path.join(TOOLS, "law", "codes")):
        return os.path.join(TOOLS, "law")
    for name in ("law", "kledg-law"):
        p = os.path.join(os.path.dirname(TOOLS), name)
        if os.path.isdir(os.path.join(p, "codes")):
            return p
    return os.path.join(os.path.dirname(TOOLS), "kledg-law")


ROOT = _law_root()

# The LEGI database of the DILA (sources/legi/fetch.sh builds it), or LEGI_DB.
DEFAULT_LEGI = os.path.expanduser("~/legal-data/legi/legi.sqlite")
LEGI_DB = os.environ.get("LEGI_DB", DEFAULT_LEGI)


def rel(p):
    """A path as the messages give it: from the root of the law checkout."""
    return os.path.relpath(p, ROOT)
