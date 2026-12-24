#!/usr/bin/env python3
"""European Union texts that French tax law applies, laid out like the codes:
one folder per title, chapter and section, one Markdown file per article or
annex, with a section for each consolidated version whose text differs.

  eu.py sync      write eu/ from the consolidated texts
  eu.py check     check eu/ is what sync writes

The source is the Publications Office of the EU (Cellar), French XHTML of
each consolidated version, saved by `eu.py fetch` to ~/legal-data/eu/raw
(or EU_DIR) as <CELEX of the consolidation>.fra.xhtml:

  curl -L -H 'Accept: application/xhtml+xml' -H 'Accept-Language: fra' \\
    http://publications.europa.eu/resource/celex/02006L0112-20250414

A consolidated version is a documentation tool of the Publications Office;
only the texts published in the Official Journal are authentic.
"""
import glob
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import markdown  # noqa: E402
from lib.files import files_under, write_changed  # noqa: E402
from lib.paths import ROOT  # noqa: E402

EU = os.path.join(ROOT, "eu")
RAW = os.environ.get("EU_DIR", os.path.expanduser("~/legal-data/eu/raw"))
HEADER = "Written by `python3 -I law-tools/sync/eu.py sync` from the consolidated texts of the Publications Office: do not edit."
X = "{http://www.w3.org/1999/xhtml}"

# CELEX of the basic act -> (folder, title)
TEXTS = {
    "32006L0112": ("directive_2006_112_tva",
                   "Directive 2006/112/CE du Conseil du 28 novembre 2006 relative au système commun de taxe sur la valeur ajoutée"),
}
LEVELS = {"tis": "titre", "cpt": "chapitre", "sct": "section", "sbs": "sous_section", "prt": "partie"}


def cls(e):
    return (e.get("class") or "").split()


def flat(e):
    """Text of an element, without the amendment markers (▼M27) and with <sup>."""
    if "modref" in cls(e) or "arrow" in cls(e):
        return ""
    out = [e.text or ""]
    for c in e:
        t = flat(c)
        if c.tag == X + "span" and "superscript" in cls(c):
            t = f"<sup>{t}</sup>"
        out.append(t)
        out.append(c.tail or "")
    return "".join(out)


def clean(s):
    s = re.sub(r"[ \t\r\n ]+", " ", s).strip()
    return s.replace("▼", "").replace("►", "").replace("◄", "").strip()


def blocks(e, indent=0):
    """Markdown blocks of an element's content."""
    out = []
    for c in e:
        tag, k = c.tag.replace(X, ""), cls(c)
        if "modref" in k or "arrow" in k or tag in ("hr",):
            continue
        if tag == "table":
            rows = []
            for tr in c.iter(X + "tr"):
                rows.append([clean(flat(td)).replace("|", "\\|") for td in tr if td.tag in (X + "td", X + "th")])
            rows = [r for r in rows if any(r)]
            if rows:
                w = max(len(r) for r in rows)
                rows = [r + [""] * (w - len(r)) for r in rows]
                out.append(markdown.table(rows))
            continue
        if "grid-list" in k:
            cols = [x for x in c if x.tag == X + "div"]
            label = clean(flat(cols[0])) if cols else ""
            inner = blocks(cols[1], indent + 1) if len(cols) > 1 else []
            pad = ""
            if inner:
                first = inner[0].lstrip()
                out.append(f"{pad}{label} {first}")
                out += inner[1:]
            elif label:
                out.append(pad + label)
            continue
        if tag == "div" and "norm" in k and any(x.tag == X + "span" and "no-parag" in cls(x) for x in c):
            label = clean(flat(next(x for x in c if "no-parag" in cls(x))))
            rest = [x for x in c if "no-parag" not in cls(x)]
            wrap = ET.Element("div")
            wrap.extend(rest)
            inner = blocks(wrap, indent)
            if inner:
                out.append(f"{label} {inner[0].lstrip()}")
                out += inner[1:]
            continue
        if tag == "p":
            t = clean(flat(c))
            if t:
                out.append(t)
            continue
        out += blocks(c, indent)
    return out


def title_of(div):
    """Heading of a title, chapter or section: the paragraphs before its first subdivision."""
    parts = []
    for c in div:
        if c.tag == X + "div" and (c.get("id") or ""):
            break
        if c.tag == X + "p":
            t = clean(flat(c))
            if t:
                parts.append(t)
        elif c.tag == X + "div":
            t = clean(flat(c))
            if t:
                parts.append(t)
    return " ".join(parts)


def roman(s):
    return s.lower()


def walk(div, path, crumbs, out):
    for c in div:
        if c.tag != X + "div":
            continue
        i = c.get("id") or ""
        last = i.split(".")[-1]
        if last.startswith("art_"):
            heading = next((clean(flat(p)) for p in c if "title-article-norm" in cls(p)), last)
            sub = next((clean(flat(p)) for p in c if "stitle-article-norm" in cls(p)), "")
            body = [x for x in c if "title-article-norm" not in cls(x) and "stitle-article-norm" not in cls(x)]
            wrap = ET.Element("div")
            wrap.extend(body)
            num = last[4:]
            out.append((os.path.join(*path, f"article_{num.lower()}.md") if path else f"article_{num.lower()}.md",
                        heading + (f", {sub}" if sub else ""), crumbs, "\n\n".join(blocks(wrap))))
        elif last.startswith("anx_"):
            heading = clean(flat(next((p for p in c.iter(X + "p") if "title-annex-1" in cls(p) or "doc-ti" in cls(p)), c)))[:200]
            out.append((f"annexe_{last[4:].lower()}.md", f"Annexe {last[4:]}", crumbs, "\n\n".join(blocks(c))))
        else:
            m = re.match(r"([a-z]+)_(.+)", last)
            if m and m.group(1) in LEVELS:
                name = f"{LEVELS[m.group(1)]}_{roman(m.group(2))}"
                walk(c, path + [name], crumbs + [title_of(c)], out)
            else:
                walk(c, path, crumbs, out)


def parse(f):
    root = ET.parse(f).getroot()
    body = root.find(X + "body")
    out = []
    walk(body, [], [], out)
    return out


def versions(celex):
    base = "0" + celex[1:]
    files = sorted(glob.glob(os.path.join(RAW, f"{base}-*.fra.xhtml")))
    return [(re.search(r"-(\d{8})\.fra", f).group(1), f) for f in files]


def iso(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def plan():
    files = {}
    index = ["# Textes de l'Union européenne", "", HEADER, ""]
    for celex, (folder, title) in TEXTS.items():
        vs = versions(celex)
        if not vs:
            sys.exit(f"no consolidated version of {celex} in {RAW}: run eu.py fetch")
        arts, order = {}, []
        for d, f in vs:
            for rel, heading, crumbs, text in parse(f):
                if rel not in arts:
                    arts[rel] = {"heading": heading, "crumbs": crumbs, "versions": []}
                    order.append(rel)
                a = arts[rel]
                a["heading"], a["crumbs"] = heading, crumbs
                if not a["versions"] or a["versions"][-1][1] != text:
                    a["versions"].append((d, text))
        dates = [d for d, _ in vs]
        for rel in order:
            a = arts[rel]
            lines = [f"## {title}, {a['heading']}", ""]
            if a["crumbs"]:
                lines += ["_" + " > ".join(c for c in a["crumbs"] if c) + "_", ""]
            for k, (d, text) in enumerate(a["versions"]):
                nxt = a["versions"][k + 1][0] if k + 1 < len(a["versions"]) else None
                span = f"du {iso(d)}" + (f" au {iso(nxt)}" if nxt else "")
                lines += [f"### Version consolidée {span} | CELEX 0{celex[1:]}-{d}", "", text or "_(supprimé)_", ""]
            files[os.path.join(folder, rel)] = "\n".join(lines).rstrip() + "\n"
        readme = [f"# {title}", "",
                  f"{len(order)} articles and annexes, consolidated versions of "
                  + ", ".join(iso(d) for d in dates)
                  + f" (CELEX 0{celex[1:]}). Only the texts published in the Official Journal are authentic. {HEADER}", ""]
        readme += [f"- [{arts[r]['heading']}]({r})" for r in order]
        files[os.path.join(folder, "README.md")] = "\n".join(readme) + "\n"
        index.append(f"- [{title}]({folder}/README.md)")
    files["README.md"] = "\n".join(index) + "\n"
    return files


def fetch():
    """Download the consolidated versions listed by Cellar for each text."""
    os.makedirs(RAW, exist_ok=True)
    for celex in TEXTS:
        notice = subprocess.run(["curl", "-s", "-L", "-m", "120", "-H", "Accept: application/xml;notice=branch",
                                 "-H", "Accept-Language: fra", f"http://publications.europa.eu/resource/celex/{celex}"],
                                capture_output=True, text=True).stdout
        for c in sorted(set(re.findall(r"0" + celex[1:] + r"-\d{8}", notice))):
            out = os.path.join(RAW, f"{c}.fra.xhtml")
            if os.path.exists(out):
                continue
            subprocess.run(["curl", "-s", "-f", "-L", "-m", "300", "-H", "Accept: application/xhtml+xml",
                            "-H", "Accept-Language: fra", "-o", out,
                            f"http://publications.europa.eu/resource/celex/{c}"])
            print(c, os.path.getsize(out) if os.path.exists(out) else "not available")


def existing():
    """{path under eu/: path} of every .md file."""
    return {os.path.relpath(p, EU): p for p in files_under(EU, ".md")}


def sync():
    files, have = plan(), existing()
    written = write_changed({os.path.join(EU, rel): content for rel, content in files.items()})
    removed = 0
    for rel, p in have.items():
        if rel not in files:
            os.remove(p)
            removed += 1
    print(f"eu: {len(files)} files; {written} written, {removed} removed")


def check():
    files, have = plan(), existing()
    bad = [r for r in files if r not in have or open(have[r], encoding="utf-8").read() != files[r]]
    bad += [r for r in have if r not in files]
    if bad:
        sys.exit(f"eu: {len(bad)} files differ from sync, e.g. {bad[:3]}")
    print(f"eu: {len(files)} files match the consolidated texts")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"sync": sync, "check": check, "fetch": fetch}.get(cmd, lambda: sys.exit(__doc__))()
