"""Names and text: slugs, natural order, comparing and wrapping law text."""

import re
import textwrap
import unicodedata


def ascii_slug(s):
    """'Article 39 C bis' -> 'article_39_c_bis': accents dropped, runs of other characters as one '_'."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def natural(s):
    """A sort key that orders the numbers in a string by value: '9' before '10'."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def norm(s):
    """Text as compared with the law: typographic apostrophes and spaces made plain, runs of spaces as one."""
    s = s.replace("\u2019", "'").replace("\u00a0", " ").replace("\u202f", " ")
    return re.sub(r"\s+", " ", s).strip()


def fill(body):
    """The paragraphs of a law text (one per line), wrapped at 78 columns, a blank line between them."""
    paras = [re.sub(r"[ \t\r]+", " ", p).strip() for p in (body or "").split("\n") if p.strip()]
    return "\n\n".join(textwrap.fill(p, 78, break_long_words=False, break_on_hyphens=False) for p in paras)
