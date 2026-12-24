#!/usr/bin/env python3
"""The tax administration's doctrine (BOFiP-Impôts) in force, laid out like
the codes: one folder per série and division, one Markdown file per BOI
document, with its text as published.

  bofip.py sync      write bofip/ from the BOFiP export
  bofip.py check     check bofip/ is what sync writes

The source is the "BOFiP Impôts - publications en vigueur" dataset of
data.economie.gouv.fr (bofip-vigueur, Licence Ouverte), exported as JSON to
~/legal-data/bofip/raw/bofip-vigueur.json (or BOFIP_JSON). Only the doctrine
(type "Contenu") is written; the news (type "Actualité") is not, since each
item is a pointer to a change already in the doctrine.

BOFiP is doctrine, not law: it binds the administration toward taxpayers
(LPF L80 A), not the courts. A Catala rule that relies on it says so.
"""
import json
import os
import re
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import markdown  # noqa: E402
from lib.files import files_under, write_changed  # noqa: E402
from lib.paths import ROOT  # noqa: E402

BOFIP = os.path.join(ROOT, "bofip")
SRC = os.environ.get("BOFIP_JSON", os.path.expanduser("~/legal-data/bofip/raw/bofip-vigueur.json"))
HEADER = "Written by `python3 -I law-tools/sync/bofip.py sync` from the BOFiP export: do not edit."


class Markdown(HTMLParser):
    """BOFiP HTML (p, h1-h6, ul/ol/li, table, blockquote, strong/em, sup/sub, a, br) to Markdown."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf = [], []
        self.lists, self.quote = [], 0
        self.table, self.row, self.cell = None, None, None
        self.para_num = None
        self.href = None

    # text -------------------------------------------------------------
    def text(self, s):
        (self.cell if self.cell is not None else self.buf).append(s)

    def flush(self, prefix=""):
        t = re.sub(r"[ \t\r\n ]+", " ", "".join(self.buf)).strip()
        self.buf = []
        if not t:
            return
        if self.para_num:
            t, self.para_num = f"**{self.para_num}** {t}" if not prefix else t, None
        q = "> " * self.quote
        self.out.append(q + prefix + t)

    # tags -------------------------------------------------------------
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").strip('"')
        if tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "caption") and self.cell is None:
            self.flush()
        if tag == "blockquote":
            self.quote += 1
        elif tag in ("ul", "ol"):
            self.lists.append([tag, 0])
        elif tag == "li" and self.cell is None:
            if self.lists:
                self.lists[-1][1] += 1
        elif tag == "table":
            self.flush()
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag in ("strong", "b"):
            self.text("**")
        elif tag == "em":
            self.text("*")
        elif tag == "sup":
            self.text("<sup>")
        elif tag == "sub":
            self.text("<sub>")
        elif tag == "br":
            self.text(" <br> " if self.cell is not None else "\n")
        elif tag == "a":
            self.href = (a.get("href") or "").strip('"')
            self.text("[")
        self._cls = cls

    def handle_endtag(self, tag):
        if tag == "p" and self.cell is None:
            if "numero-de-paragraphe" in getattr(self, "_pcls", ""):
                pass
            self.flush()
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self.cell is None:
            self.flush("#" * (int(tag[1]) + 1) + " ")
        elif tag == "li" and self.cell is None:
            kind, n = self.lists[-1] if self.lists else ("ul", 0)
            indent = "  " * max(len(self.lists) - 1, 0)
            self.flush(indent + (f"{n}. " if kind == "ol" else "- "))
        elif tag == "caption":
            self.flush("*") if False else self.flush()
        elif tag == "blockquote":
            self.flush()
            self.quote = max(self.quote - 1, 0)
        elif tag in ("ul", "ol"):
            self.flush()
            if self.lists:
                self.lists.pop()
        elif tag in ("td", "th") and self.cell is not None:
            c = re.sub(r"[ \t\r\n ]+", " ", "".join(self.cell)).strip().replace("|", "\\|")
            self.row.append(c)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            rows = [r for r in self.table if any(r)]
            if rows:
                w = max(len(r) for r in rows)
                rows = [r + [""] * (w - len(r)) for r in rows]
                q = "> " * self.quote
                self.out.append(markdown.table(rows, q))
            self.table = None
        elif tag in ("strong", "b"):
            self.text("**")
        elif tag == "em":
            self.text("*")
        elif tag == "sup":
            self.text("</sup>")
        elif tag == "sub":
            self.text("</sub>")
        elif tag == "a":
            h = self.href or ""
            self.text(f"]({h})" if h.startswith("http") else "]")
            self.href = None

    def handle_data(self, data):
        self.text(data)


def to_markdown(h):
    h = (h or "").replace('""', '"')
    # A paragraph number is its own <p>: join it to the paragraph that follows.
    h = re.sub(r'<p class="numero-de-paragraphe[^"]*"[^>]*>\s*(\d+)\s*</p>\s*<p([^>]*)>',
               lambda m: f"<p{m.group(2)}><strong>{m.group(1)}</strong> ", h)
    p = Markdown()
    p.feed(h)
    p.close()
    p.flush()
    md = "\n\n".join(x for x in p.out if x.strip())
    md = re.sub(r"\*\*\s*\*\*", "", md)
    return md.strip() + "\n"


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def plan():
    """{path: content} of every file sync writes."""
    data = json.load(open(SRC, encoding="utf-8"))
    docs = [r for r in data if r.get("type") == "Contenu" and r.get("identifiant_juridique")]
    count = {}
    for r in docs:
        count[r["identifiant_juridique"]] = count.get(r["identifiant_juridique"], 0) + 1
    files, folders = {}, {}
    for r in sorted(docs, key=lambda r: (r["identifiant_juridique"], r.get("debut_de_validite") or "")):
        boi = r["identifiant_juridique"]
        parts = boi.split("-")
        serie = slug(r.get("serie") or parts[1])
        division = slug(r.get("division") or "") or "general"
        name = slug(boi) + (f"_{(r.get('debut_de_validite') or '').replace('-', '')}" if count[boi] > 1 else "")
        rel = os.path.join(serie, division, name + ".md")
        title = re.sub(r"\s+", " ", r.get("titre") or boi).strip()
        body = (f"# {title}\n\n"
                f"`{boi}` · en vigueur depuis le {r.get('debut_de_validite') or '?'} · "
                f"[BOFiP]({r.get('permalien') or ''})\n\n"
                + to_markdown(r.get("contenu_html")))
        files[rel] = body
        folders.setdefault(os.path.join(serie, division), []).append((boi, title, name))
    series = {}
    for folder, items in folders.items():
        lines = [f"# BOFiP, {folder.replace(os.sep, ' / ').upper()}", "", f"{len(items)} documents. {HEADER}", ""]
        lines += [f"- [{boi}]({name}.md): {title}" for boi, title, name in items]
        files[os.path.join(folder, "README.md")] = "\n".join(lines) + "\n"
        series.setdefault(folder.split(os.sep)[0], []).append((folder.split(os.sep)[1], len(items)))
    lines = ["# BOFiP-Impôts, doctrine in force", "",
             f"{len(docs)} documents of the Bulletin officiel des finances publiques - Impôts, "
             "from the data.economie.gouv.fr dataset bofip-vigueur (Licence Ouverte). "
             "Doctrine binds the administration (LPF L80 A), not the courts. " + HEADER, ""]
    for s in sorted(series):
        divs = ", ".join(f"[{d}]({s}/{d}/README.md) ({n})" for d, n in sorted(series[s]))
        lines.append(f"- **{s.upper()}**: {divs}")
    files["README.md"] = "\n".join(lines) + "\n"
    return files


def existing():
    """{path under bofip/: path} of every .md file."""
    return {os.path.relpath(p, BOFIP): p for p in files_under(BOFIP, ".md")}


def sync():
    files, have = plan(), existing()
    written = write_changed({os.path.join(BOFIP, rel): content for rel, content in files.items()})
    removed = 0
    for rel, p in have.items():
        if rel not in files:
            os.remove(p)
            removed += 1
    n = sum(1 for r in files if not r.endswith("README.md"))
    print(f"bofip: {n} documents; {written} files written, {removed} removed")


def check():
    files, have = plan(), existing()
    bad = [r for r in files if r not in have or open(have[r], encoding="utf-8").read() != files[r]]
    bad += [r for r in have if r not in files]
    if bad:
        sys.exit(f"bofip: {len(bad)} files differ from sync, e.g. {bad[:3]}")
    print(f"bofip: {len(files)} files match the BOFiP export")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"sync": sync, "check": check}.get(cmd, lambda: sys.exit(__doc__))()
