"""The files a sync owns: finding them, writing those that changed, finding stale ones."""

import os
import re


def files_under(top, ext):
    """Every file under top whose name ends with ext, sorted."""
    found = []
    for d, _, fs in os.walk(top):
        found += [os.path.join(d, f) for f in fs if f.endswith(ext)]
    return sorted(found)


def differs(path, content):
    """Is path missing, or other than content?"""
    if not os.path.exists(path):
        return True
    with open(path, encoding="utf-8") as h:
        return h.read() != content


def write_changed(want):
    """Writes each {path: content} of want that differs; returns how many."""
    written = 0
    for p, content in want.items():
        if differs(p, content):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as h:
                h.write(content)
            written += 1
    return written


def out_of_sync(want, have):
    """The files of want that differ from it, then those of have that want does not hold (sorted)."""
    return [p for p, c in want.items() if differs(p, c)] + sorted(set(have) - set(want))


def remove_empty_dirs(top):
    """Removes the empty folders under top (deepest first), top included."""
    for d, _, _ in sorted(os.walk(top), key=lambda x: -len(x[0])):
        if not os.listdir(d):
            os.rmdir(d)


def module_of(path):
    """The module an article in Catala declares on its first line ("> Module Cgi_287"), or None."""
    with open(path, encoding="utf-8") as h:
        m = re.match(r"^> Module (\S+)$", h.readline().strip())
    return m.group(1) if m else None
