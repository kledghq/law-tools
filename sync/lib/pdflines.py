"""The lines of a PDF, as law-tools/sync/anc_lines.sh writes them (macos/anc_lines.swift)."""

import collections
import re
import sys

# A line of the PDF: its box (x0, top, x1, bottom) in points from the page's
# top left. Several lines with the same top are the cells of a table row.
Line = collections.namedtuple("Line", "page cls bold size x0 top x1 bottom text")


def read_tsv(path):
    """[Line] of a .tsv file: page, colour class, bold, size, box and text, tab-separated."""
    out = []
    with open(path, encoding="utf-8") as h:
        for raw in h:
            f = raw.rstrip("\n").split("\t", 8)
            if len(f) < 9:
                sys.exit(f"{path} is from an older law-tools/sync/anc_lines.sh (no positions): run it again")
            page, cls, bold, size, x0, top, x1, bottom, text = f
            text = re.sub(r"[\u00a0\u202f]", " ", text).strip()
            out.append(Line(int(page), cls, bold == "1", float(size), float(x0), float(top), float(x1), float(bottom), text))
    return out
