#!/usr/bin/env python3
"""European Union texts that French tax law applies, laid out like the codes:
one folder per part, title, chapter and section, one Markdown file per
article or annex, with a section for each version whose text differs.

  eu.py fetch      download the versions of each text to ~/legal-data/eu/raw
  eu.py sync       write eu/ from them
  eu.py check      check eu/ is what sync writes, and every article in
                   Catala against the text of its versions
  eu.py implement eu/.../article_52.md [--since DAY]
                   turn an article into an article in Catala

The source is the Publications Office of the EU (Cellar): the French XHTML
of each consolidated version of a text, saved by `eu.py fetch` to
~/legal-data/eu/raw (or EU_DIR) as <CELEX of the consolidation>.fra.xhtml
("/" written "_"):

  curl -L -H 'Accept: application/xhtml+xml' -H 'Accept-Language: fra' \\
    http://publications.europa.eu/resource/celex/02006L0112-20250414

Each text holds every version in force on 1 January 2019 (SINCE) or later:
the consolidated version in force that day and the later ones. A text whose
first consolidation is later than its entry into force (the withdrawal
agreement) also holds the act as published in the Official Journal, from
its entry into force ("base"). A notice published in the Official Journal
about an article (the date the withdrawal agreement entered into force)
follows the article in its own section, "### <title> | CELEX <celex>".

A protocol of an act (the protocol on Ireland and Northern Ireland of the
withdrawal agreement) is held as a text of its own, in a folder under its
act's, from the versions of the act: its articles, numbered from 1 again,
and its annexes.

A consolidated version is a documentation tool of the Publications Office;
only the texts published in the Official Journal are authentic.

check, like law.py check: the .md files and READMEs are what sync writes;
an article in Catala (article_<n>.catala_fr in place of its .md) has each
"### Version [consolidée] du A [au B] | CELEX X" heading naming a version of
the article with these dates, every paragraph quoted under it (code blocks,
tables, "[...]" and notes in parentheses skipped) appears word for word in
that version, no later version is left out, and the paragraphs quoted
under a notice heading are in the notice. A file eu/article_<name>_types.catala_fr
declares types shared by the articles in Catala (the countries), and quotes
nothing.

Run with python3 -I.
"""
import argparse
import os
import re
import subprocess
import sys
import urllib.parse
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import markdown  # noqa: E402
from lib.files import files_under, module_of, out_of_sync, remove_empty_dirs, write_changed  # noqa: E402
from lib.paths import ROOT, rel  # noqa: E402
from lib.summary import PLACEHOLDER, placeholder_errors  # noqa: E402
from lib.text import ascii_slug, fill, norm  # noqa: E402

EU = os.path.join(ROOT, "eu")
RAW = os.environ.get("EU_DIR", os.path.expanduser("~/legal-data/eu/raw"))
HEADER = "Written by `python3 -I law-tools/sync/eu.py sync` from the texts of the Publications Office: do not edit."
X = "{http://www.w3.org/1999/xhtml}"
SINCE = "2019-01-01"

# Each text: the CELEX of the act, its folder under eu/, the prefix of its
# modules, its title. annexes: False for a treaty, whose annexes are those of
# its protocols, not held. base: the day the act as published entered into
# force, when no consolidated version covers it. notes: {article number:
# (CELEX, title)} of a notice of the Official Journal held with the article.
# protocol: the title of a protocol of the act, held as a text of its own
# (its articles and annexes, numbered from 1), read from the versions of
# the act.
TEXTS = [
    {"celex": "32006L0112", "folder": "directive_2006_112_tva", "module": "Directive_2006_112",
     "title": "Directive 2006/112/CE du Conseil du 28 novembre 2006 relative au système commun de taxe sur la valeur ajoutée"},
    {"celex": "32011R0282", "folder": "reglement_execution_2011_282_tva", "module": "Reglement_2011_282",
     "title": "Règlement d'exécution (UE) n° 282/2011 du Conseil du 15 mars 2011 portant mesures d'exécution de la directive 2006/112/CE relative au système commun de taxe sur la valeur ajoutée"},
    {"celex": "12016M/TXT", "folder": "traite_sur_l_union_europeenne", "module": "Tue", "annexes": False,
     "title": "Traité sur l'Union européenne (version consolidée)"},
    {"celex": "12020W/TXT", "folder": "accord_de_retrait_du_royaume_uni", "module": "Accord_retrait", "base": "2020-02-01",
     "notes": {"185": ("52020XG0131(01)", "Avis relatif à l'entrée en vigueur de l'accord sur le retrait")},
     "title": "Accord sur le retrait du Royaume-Uni de Grande-Bretagne et d'Irlande du Nord de l'Union européenne et de la Communauté européenne de l'énergie atomique"},
    {"celex": "12020W/TXT", "folder": "accord_de_retrait_du_royaume_uni/protocole_irlande_irlande_du_nord",
     "module": "Protocole_irlande", "base": "2020-02-01", "protocol": "PROTOCOLE SUR L'IRLANDE ET L'IRLANDE DU NORD",
     "title": "Protocole sur l'Irlande et l'Irlande du Nord de l'accord sur le retrait du Royaume-Uni de Grande-Bretagne et d'Irlande du Nord de l'Union européenne et de la Communauté européenne de l'énergie atomique"},
    {"celex": "21994A0103(01)", "folder": "accord_sur_l_espace_economique_europeen", "module": "Eee",
     "title": "Accord sur l'Espace économique européen"},
]
LEVELS = {"tis": "titre", "cpt": "chapitre", "sct": "section", "sbs": "sous_section", "prt": "partie"}
HEADING = re.compile(r"^###\s+Version\s+(?:consolidée\s+)?du\s+(\d{4}-\d{2}-\d{2})(?:\s+au\s+(\d{4}-\d{2}-\d{2}))?\s*\|\s*CELEX\s+(\S+)\s*$")
NOTE = re.compile(r"^###\s+(?!Version\b)(.+?)\s*\|\s*CELEX\s+(\S+)\s*$")


def consolidated(celex):
    """The CELEX of the consolidated versions of an act: 32006L0112 -> 02006L0112."""
    return "0" + celex[1:]


def raw_file(celex):
    return os.path.join(RAW, celex.replace("/", "_") + ".fra.xhtml")


def iso(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def url_of(celex):
    return f"https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:{celex}"


# ---------------------------------------------------------------- reading the XHTML

def cls(e):
    return (e.get("class") or "").split()


def note_ref(e):
    """A call of a footnote: <a href="#E0485">(<span>485</span>)</a>."""
    return e.tag == X + "a" and (e.get("href") or "").startswith("#")


def flat(e):
    """Text of an element, without the amendment markers (▼M27), the calls of
    footnotes and the marks of deleted text, with <sup>."""
    if "modref" in cls(e) or "arrow" in cls(e) or note_ref(e):
        return ""
    out = [e.text or ""]
    for c in e:
        t = flat(c)
        if c.tag == X + "span" and ("superscript" in cls(c) or "oj-super" in cls(c)):
            t = f"<sup>{t}</sup>"
        out.append(t)
        out.append(c.tail or "")
    return "".join(out)


def clean(s):
    s = re.sub(r"[ \t\r\n\u00a0]+", " ", s).strip()
    s = re.sub(r"►[A-Z]\d*|◄|▼[A-Z]\d*|▼", "", s)
    # A deletion, "►M187 ————— ◄": the dashes of the deleted words.
    s = re.sub(r"\s*—{3,}\s*", " ", s)
    # The call of a footnote the flat format leaves empty: "du Conseil ()".
    s = re.sub(r" ?\(\)", "", s)
    s = re.sub(r" +([,.;:)])", r"\1", s)
    return re.sub(r" {2,}", " ", s).strip()


BLOCK = {"p", "div", "table"}


def list_rows(t):
    """The rows of a table that lays out a list (the Official Journal's
    format: "a)" in the first cell, the text in the second), or None."""
    rows = []
    for tr in t.iter(X + "tr"):
        cells = [td for td in tr if td.tag in (X + "td", X + "th")]
        if len(cells) != 2:
            return None
        label = clean(flat(cells[0]))
        if not re.fullmatch(r"(\(?[0-9a-zivx]{1,5}[).]|[—–-]|[0-9]+\.)", label):
            return None
        rows.append((label, cells[1]))
    return rows or None


def blocks(e):
    """Markdown blocks of an element's content."""
    out = []
    if not any(c.tag.replace(X, "") in BLOCK for c in e):
        t = clean(flat(e))
        return [t] if t else []
    lead = clean(e.text or "")
    if lead:
        out.append(lead)
    for c in e:
        tag, k = c.tag.replace(X, ""), cls(c)
        if "modref" in k or "arrow" in k or tag in ("hr", "col") or "oj-note" in k or "footnote" in k:
            continue
        if tag == "table":
            items = list_rows(c)
            if items:
                for label, cell in items:
                    inner = blocks(cell)
                    if inner:
                        out.append(f"{label} {inner[0]}")
                        out += inner[1:]
                continue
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
            inner = blocks(cols[1]) if len(cols) > 1 else []
            if inner:
                out.append(f"{label} {inner[0]}")
                out += inner[1:]
            elif label:
                out.append(label)
            continue
        if tag == "div" and "norm" in k and any(x.tag == X + "span" and "no-parag" in cls(x) for x in c):
            label = clean(flat(next(x for x in c if "no-parag" in cls(x))))
            wrap = ET.Element("div")
            wrap.extend([x for x in c if "no-parag" not in cls(x)])
            inner = blocks(wrap)
            if inner:
                out.append(f"{label} {inner[0]}")
                out += inner[1:]
            continue
        if tag in ("p", "span", "a"):
            t = clean(flat(c))
            if t:
                out.append(t)
        else:
            out += blocks(c)
        tail = clean(c.tail or "")
        if tail:
            out.append(tail)
    return out


def number_of(heading):
    """'Article 369 octies' -> '369_octies', 'Article premier' -> '1'."""
    m = re.match(r"Article\s+(.+)$", heading)
    num = m.group(1) if m else heading
    num = re.sub(r"^(premier|1er)\b", "1", num.strip(), flags=re.I)
    return ascii_slug(num)


def title_of(div):
    """Heading of a title, chapter or section: the paragraphs before its first subdivision."""
    parts = []
    for c in div:
        if c.tag == X + "div" and (c.get("id") or "") and "eli-title" not in cls(c):
            break
        if c.tag in (X + "p", X + "div"):
            t = clean(flat(c))
            if t:
                parts.append(t)
    return " ".join(parts)


def article_parts(c):
    """(heading, subtitle, body elements) of an article's subdivision."""
    heading, sub, body = None, "", []
    for x in c:
        k = cls(x)
        if heading is None and ("title-article-norm" in k or "oj-ti-art" in k):
            heading = clean(flat(x))
        elif "stitle-article-norm" in k or "oj-sti-art" in k:
            sub = clean(flat(x))
        elif "eli-title" in k:
            sub = clean(flat(x))
        else:
            body.append(x)
    return heading, sub, body


def level_number(n):
    """The number of a title, chapter or section in a folder name, as the
    ids of the XHTML give it, the ordinals of some versions in Roman
    numerals: 'XII' -> 'xii', 'PREMIER' -> 'i', 'DEUXIEME' -> 'ii'."""
    n = ascii_slug(n)
    ordinals = {ascii_slug(k): v for k, v in ORDINALS.items()}
    return ROMAN[ordinals[n]] if n in ordinals else n


def walk(div, path, crumbs, out):
    for c in div:
        if c.tag != X + "div":
            continue
        i = c.get("id") or ""
        last = i.split(".")[-1]
        if last.startswith("art_"):
            heading, sub, body = article_parts(c)
            heading = heading or last
            wrap = ET.Element("div")
            wrap.extend(body)
            name = f"article_{number_of(heading)}.md"
            out.append((os.path.join(*path, name) if path else name,
                        heading + (f", {sub}" if sub else ""), crumbs, "\n\n".join(b for b in blocks(wrap) if b.strip())))
        elif last.startswith("anx_"):
            out.append((f"annexe_{last[4:].lower()}.md", f"Annexe {last[4:]}", crumbs, "\n\n".join(b for b in blocks(c) if b.strip())))
        else:
            m = re.match(r"([a-z]+)_(.+)", last)
            if m and m.group(1) in LEVELS:
                name = f"{LEVELS[m.group(1)]}_{level_number(m.group(2))}"
                walk(c, path + [name], crumbs + [title_of(c)], out)
            else:
                walk(c, path, crumbs, out)


LEVEL_WORDS = {"partie": 0, "titre": 1, "chapitre": 2, "section": 3}
ORDINALS = {"première": 1, "premier": 1, "deuxième": 2, "troisième": 3, "quatrième": 4, "cinquième": 5,
            "sixième": 6, "septième": 7, "huitième": 8, "neuvième": 9, "dixième": 10}
ROMAN = ["", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"]


def level_of(label):
    """'TITRE VI' -> ('titre', 'vi'), 'PREMIÈRE PARTIE' -> ('partie', 'i'), else None."""
    words = label.lower().split()
    if len(words) >= 2 and words[0] in LEVEL_WORDS:
        return words[0], level_number(words[1])
    if len(words) >= 2 and words[1] == "partie" and words[0] in ORDINALS:
        return "partie", ROMAN[ORDINALS[words[0]]]
    return None


def walk_flat(body, out):
    """A text whose parts, titles, chapters, sections and articles are
    paragraphs of the body (title-division-1, title-division-2,
    title-article-norm): the treaties, and the first consolidated versions
    of the withdrawal agreement. Up to its first protocol or annex (a
    title-annex-1, or the signatures or a preamble after the articles)."""
    levels, crumbs = [], []
    art = None
    pending = None
    seen_article = False

    def close():
        if art:
            wrap = ET.Element("div")
            wrap.extend(art["body"])
            name = f"article_{number_of(art['heading'])}.md"
            out.append((os.path.join(*art["path"], name) if art["path"] else name,
                        art["heading"] + (f", {art['sub']}" if art["sub"] else ""), list(art["crumbs"]),
                        "\n\n".join(b for b in blocks(wrap) if b.strip())))

    for c in body:
        k = cls(c)
        # The signatures (images) end the act.
        if "title-annex-1" in k or "separator-annex" in k or (seen_article and ("preamble" in k or c.find(".//" + X + "img") is not None)):
            break
        if "title-division-1" in k:
            close()
            art = None
            label = clean(flat(c))
            lv = level_of(label)
            if lv:
                depth = LEVEL_WORDS[lv[0]]
                keep = [i for i, (kind, _) in enumerate(levels) if LEVEL_WORDS[kind] < depth]
                levels = [levels[i] for i in keep] + [lv]
                crumbs = [crumbs[i] for i in keep] + [label]
                pending = len(crumbs) - 1
            continue
        if "title-division-2" in k and pending is not None:
            crumbs[pending] = f"{crumbs[pending]} {clean(flat(c))}"
            pending = None
            continue
        if "title-article-norm" in k:
            close()
            seen_article = True
            art = {"heading": clean(flat(c)), "sub": "", "path": [f"{a}_{b}" for a, b in levels],
                   "crumbs": list(crumbs), "body": []}
            continue
        if art is None:
            continue
        if "stitle-article-norm" in k and not art["body"]:
            art["sub"] = clean(flat(c))
            continue
        art["body"].append(c)
    close()


ANNEX = re.compile(r"ANNEXE (\d+)$")


def protocol_annex(label, elements, out):
    """An annex of a protocol: its elements after the title "ANNEXE 3"."""
    m = ANNEX.match(label)
    wrap = ET.Element("div")
    wrap.extend(elements)
    out.append((f"annexe_{m.group(1)}.md", f"Annexe {m.group(1)}", [], "\n\n".join(b for b in blocks(wrap) if b.strip())))


def doc_title(div):
    """The title of a document of the Official Journal (a protocol, an annex): its oj-doc-ti paragraph."""
    p = next((p for p in div.iter(X + "p") if "oj-doc-ti" in cls(p)), None)
    return clean(flat(p)) if p is not None else ""


def parse_protocol(body, title):
    """The articles and annexes of a protocol of an act: in the act as
    published, a document of the Official Journal for the protocol and one
    for each of its annexes; in a consolidated version, the paragraphs from
    the protocol's title to the next protocol or the annexes of the act."""
    out = []
    docs = [d for d in body if d.tag == X + "div"]
    start = next((i for i, d in enumerate(docs) if doc_title(d) == title), None)
    if start is not None:
        walk(docs[start], [], [], out)
        for d in docs[start + 1:]:
            label = doc_title(d)
            if not ANNEX.match(label):
                break
            inner = next(x for x in d.iter(X + "div") if (x.get("id") or "").startswith("anx_"))
            protocol_annex(label, [x for x in inner if "oj-doc-ti" not in cls(x)], out)
        return out
    parent, idx = None, None
    for e in body.iter():
        for i, c in enumerate(e):
            if c.tag == X + "p" and clean(flat(c)) == title:
                parent, idx = e, i
    if parent is None:
        sys.exit(f"no protocol {title!r}")
    kids = []
    for c in list(parent)[idx + 1:]:
        t = clean(flat(c)) if c.tag == X + "p" else ""
        if t.startswith("PROTOCOLE ") or t == "ANNEXES":
            break
        kids.append(c)
    cuts = [i for i, c in enumerate(kids) if c.tag == X + "p" and ANNEX.match(clean(flat(c)))]
    walk_flat(kids[:cuts[0]] if cuts else kids, out)
    for k, i in enumerate(cuts):
        end = cuts[k + 1] if k + 1 < len(cuts) else len(kids)
        protocol_annex(clean(flat(kids[i])), kids[i + 1:end], out)
    return out


def parse(f, protocol=None):
    body = ET.parse(f).getroot().find(X + "body")
    if protocol:
        return parse_protocol(body, protocol)
    out = []
    eli = any("eli-subdivision" in cls(d) and (d.get("id") or "").split(".")[-1].startswith("art_")
              for d in body.iter(X + "div"))
    if eli:
        walk(body, [], [], out)
    else:
        walk_flat(body, out)
    # The Official Journal numbers the articles of a protocol from 1 again:
    # an article is the first of its number, that of the act itself (the
    # protocol's articles sit outside the act's parts, so the number, not
    # the path, tells them apart).
    seen, first = set(), []
    for item in out:
        name = os.path.basename(item[0])
        if name not in seen:
            seen.add(name)
            first.append(item)
    return first


def notice_text(f):
    """The paragraphs of a notice of the Official Journal, after its title."""
    body = ET.parse(f).getroot().find(X + "body")
    paras = []
    for p in body.iter(X + "p"):
        k = cls(p)
        if "oj-normal" in k or "norm" in k:
            t = clean(flat(p))
            if t:
                paras.append(t)
    return "\n\n".join(paras)


# ---------------------------------------------------------------- versions

def consolidations(text):
    """[(yyyymmdd, celex)] of the consolidated versions held in RAW."""
    base = consolidated(text["celex"]).replace("/", "_")
    out = []
    for f in sorted(os.listdir(RAW)) if os.path.isdir(RAW) else []:
        m = re.fullmatch(re.escape(base) + r"-(\d{8})\.fra\.xhtml", f)
        if m:
            out.append((m.group(1), consolidated(text["celex"]) + "-" + m.group(1)))
    return out


def wanted(dates, base=None):
    """The dates to hold: from the version in force on SINCE (or on the day
    the act entered into force, when later)."""
    if base:
        return [d for d in dates if d >= base.replace("-", "")]
    before = [d for d in dates if d <= SINCE.replace("-", "")]
    first = before[-1] if before else min(dates, default="")
    return [d for d in dates if d >= first]


def versions(text):
    """[(yyyymmdd, celex, file)] of the versions of a text, oldest first."""
    cons = consolidations(text)
    keep = set(wanted([d for d, _ in cons], text.get("base")))
    out = [(d, c, raw_file(c)) for d, c in cons if d in keep]
    if text.get("base"):
        out.insert(0, (text["base"].replace("-", ""), text["celex"], raw_file(text["celex"])))
    return out


def heading(text, v, nxt):
    d, celex, _ = v
    kind = "Version consolidée" if celex != text["celex"] else "Version"
    return f"### {kind} du {iso(d)}" + (f" au {iso(nxt)}" if nxt else "") + f" | CELEX {celex}"


def articles(text):
    """{path under eu/: {"heading", "crumbs", "versions": [(version, text)], "note"}} in order."""
    vs = versions(text)
    if not vs:
        sys.exit(f"no version of {text['celex']} in {RAW}: run eu.py fetch")
    for v in vs:
        if not os.path.exists(v[2]):
            sys.exit(f"{v[2]} missing: run eu.py fetch")
    parsed = [(v, parse(v[2], text.get("protocol"))) for v in vs]
    # The act as published holds its protocols and their annexes as
    # subdivisions, which its consolidated versions do not: it is held for
    # the articles and annexes of its first consolidated version.
    if text.get("base") and len(parsed) > 1:
        kept = {os.path.basename(item[0]) for item in parsed[1][1]}
        parsed[0] = (parsed[0][0], [item for item in parsed[0][1] if os.path.basename(item[0]) in kept])
    # An article is its number: a version that moves it under a new heading
    # (a sous-section inserted) keeps its versions, at its latest place.
    arts = {}
    for v, items in parsed:
        present = set()
        for relp, head, crumbs, body in items:
            name = os.path.basename(relp)
            if not text.get("annexes", True) and name.startswith("annexe_"):
                continue
            present.add(name)
            a = arts.setdefault(name, {"heading": head, "crumbs": crumbs, "versions": [], "note": None})
            a["heading"], a["crumbs"], a["path"] = head, crumbs, os.path.join(text["folder"], relp)
            if not a["versions"] or a["versions"][-1][1] != body:
                a["versions"].append((v, body))
        # An article a later version no longer holds is repealed that day.
        for name, a in arts.items():
            if name not in present and a["versions"][-1][1] != "":
                a["versions"].append((v, ""))
    for num, (celex, title) in text.get("notes", {}).items():
        a = arts.get(f"article_{num}.md")
        if a:
            a["note"] = (celex, title, notice_text(raw_file(celex)))
    return {a["path"]: a for a in arts.values()}


def article_content(text, a, with_versions=True):
    lines = [f"## {text['title']}, {a['heading']}", ""]
    if a["crumbs"]:
        lines += ["_" + " > ".join(c for c in a["crumbs"] if c) + "_", ""]
    if not with_versions:
        return "\n".join(lines).rstrip() + "\n"
    for k, (v, body) in enumerate(a["versions"]):
        nxt = a["versions"][k + 1][0][0] if k + 1 < len(a["versions"]) else None
        lines += [heading(text, v, nxt), "", body or "_(supprimé)_", ""]
    if a["note"]:
        celex, title, body = a["note"]
        lines += [f"### {title} | CELEX {celex}", "", body, ""]
    return "\n".join(lines).rstrip() + "\n"


def catala_files():
    return files_under(EU, ".catala_fr")


def is_types(p):
    return os.path.dirname(p) == EU and os.path.basename(p).endswith("_types.catala_fr")


def plan():
    """Every file sync writes: {path: content}; and {catala path: (text, article)}."""
    files, impl = {}, {}
    catala = set(catala_files())
    index = ["# Textes de l'Union européenne", "", HEADER, ""]
    for text in TEXTS:
        arts = articles(text)
        dates = [iso(v[0]) for v in versions(text)]
        readme = [f"# {text['title']}", "",
                  f"{len(arts)} articles and annexes, versions of " + ", ".join(dates)
                  + f" (CELEX {text['celex']}, its consolidated versions {consolidated(text['celex'])}). "
                  f"Only the texts published in the Official Journal are authentic. {HEADER}", ""]
        for relp, a in arts.items():
            md = os.path.join(EU, relp)
            cf = md[:-3] + ".catala_fr"
            if cf in catala:
                impl[cf] = (text, a)
                readme.append(f"- [{a['heading']}]({os.path.relpath(cf, os.path.join(EU, text['folder']))}): in Catala, module {module_of(cf)}")
            else:
                files[md] = article_content(text, a)
                readme.append(f"- [{a['heading']}]({os.path.relpath(md, os.path.join(EU, text['folder']))})")
        files[os.path.join(EU, text["folder"], "README.md")] = "\n".join(readme) + "\n"
        index.append(f"- [{text['title']}]({text['folder']}/README.md)")
    types = [p for p in catala if is_types(p)]
    if types:
        index += ["", "Types shared by the articles in Catala:", ""]
        index += [f"- [{os.path.basename(p)}]({os.path.basename(p)}): module {module_of(p)}" for p in sorted(types)]
    files[os.path.join(EU, "README.md")] = "\n".join(index) + "\n"
    return files, impl


# ---------------------------------------------------------------- commands

def curl(url, accept, out=None):
    args = ["curl", "-s", "-f", "-L", "-m", "600", "-H", f"Accept: {accept}", "-H", "Accept-Language: fra"]
    if out:
        return subprocess.run(args + ["-o", out, url]).returncode == 0
    return subprocess.run(args + [url], capture_output=True, text=True).stdout


def resource(celex):
    return "http://publications.europa.eu/resource/celex/" + urllib.parse.quote(celex, safe="")


def get(celex):
    out = raw_file(celex)
    if os.path.exists(out):
        return
    ok = curl(resource(celex), "application/xhtml+xml", out)
    print(celex, os.path.getsize(out) if ok and os.path.exists(out) else "not available")


def cmd_fetch(args):
    """Download the versions of each text: its consolidated versions listed
    by Cellar from the one in force on SINCE, the act itself when it has a
    base day, and the notices held with its articles."""
    os.makedirs(RAW, exist_ok=True)
    for text in TEXTS:
        # A protocol is read from the versions of its act.
        if text.get("protocol"):
            continue
        notice = curl(resource(text["celex"]), "application/xml;notice=branch")
        base = consolidated(text["celex"])
        found = sorted(set(re.findall(re.escape(urllib.parse.quote(base, safe="")) + r"-(\d{8})", notice)
                           + re.findall(re.escape(base) + r"-(\d{8})", notice)))
        for d in wanted(found, text.get("base")):
            get(f"{base}-{d}")
        if text.get("base"):
            get(text["celex"])
        for celex, _ in text.get("notes", {}).values():
            get(celex)


def generated_files():
    return set(files_under(EU, ".md"))


def cmd_sync(args):
    want, _ = plan()
    removed = 0
    for p in generated_files() - set(want):
        os.remove(p)
        removed += 1
    written = write_changed(want)
    remove_empty_dirs(EU)
    print(f"eu: {len(want)} files; {written} written, {removed} removed")


def tag(module, d):
    return f"{module.replace('_', '')}_{d.replace('-', '_')}"


def wrap(body):
    """The paragraphs of a text wrapped at 78 columns, its tables as they are."""
    return "\n\n".join(p if p.startswith("|") else fill(p) for p in body.split("\n\n") if p.strip())


def cmd_implement(args):
    md = os.path.abspath(args.file)
    hit = None
    for text in TEXTS:
        for relp, a in articles(text).items():
            if os.path.join(EU, relp) == md:
                hit = (text, relp, a)
    if not hit:
        sys.exit(f"{args.file}: no article of the texts of eu.py")
    text, relp, a = hit
    out = md[:-3] + ".catala_fr"
    if os.path.exists(out):
        sys.exit(f"{rel(out)} exists")
    num = os.path.basename(relp)[len("article_"):-len(".md")]
    module = f"{text['module']}_{num}"
    held = a["versions"]
    spans = []
    for k, (v, body) in enumerate(held):
        nxt = held[k + 1][0][0] if k + 1 < len(held) else None
        if nxt is None or iso(nxt) > args.since:
            spans.append((v, body, nxt))
    ctors = "\n".join(f"  -- {tag(module, iso(v[0]))}" for v, _, _ in spans)
    picker = ["champ d'application TexteApplicable:", "  étiquette avant_premiere_version", "  définition texte égal à AucunTexte"]
    prev = "avant_premiere_version"
    for i, (v, _body, _) in enumerate(spans):
        picker += ["", f"  étiquette version_{i + 1}", f"  exception {prev}",
                   f"  définition texte sous condition date_appréciation >= |{iso(v[0])}|",
                   f"  conséquence égal à {tag(module, iso(v[0]))}"]
        prev = f"version_{i + 1}"
    sections = []
    for v, body, nxt in spans:
        sections += [heading(text, v, nxt), "", f"Source : {url_of(v[1])}", "", wrap(body) or "_(supprimé)_", ""]
    if a["note"]:
        celex, title, body = a["note"]
        sections += [f"### {title} | CELEX {celex}", "", f"Source : {url_of(celex)}", "", wrap(body), ""]
    head = article_content(text, a, with_versions=False).rstrip("\n")
    content = f"""> Module {module}

{head}

{PLACEHOLDER} Versions tenues : une section par
version ci-dessous. Avant le {iso(spans[0][0][0])}, pas de règle : TexteApplicable
donne AucunTexte.

```catala-metadata
déclaration énumération Texte:
  -- AucunTexte
{ctors}

déclaration champ d'application TexteApplicable:
  entrée date_appréciation contenu date
  résultat texte contenu Texte
```

### Texte applicable

```catala
{chr(10).join(picker)}
```

{chr(10).join(sections).rstrip()}

### Tests
"""
    with open(out, "w", encoding="utf-8") as h:
        h.write(content)
    os.remove(md)
    subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "law.py"), "links"], check=True)
    cmd_sync(args)
    print(rel(out))


def sections(path):
    """(heading match or bad heading, quoted paragraphs) for each version or notice heading."""
    with open(path, encoding="utf-8") as h:
        text = re.sub(r"```.*?```", "\n\n", h.read(), flags=re.S)
    out, cur, paras = [], None, []
    for block in re.split(r"\n\s*\n", text):
        lines = [x for x in block.strip().split("\n") if x.strip()]
        if not lines:
            continue
        if lines[0].startswith("#"):
            if cur:
                out.append((cur, paras))
            cur, paras = None, []
            first = lines[0].strip()
            if first.startswith("### Version"):
                cur = HEADING.match(first) or ("bad", first)
            elif NOTE.match(first):
                cur = NOTE.match(first)
            lines = lines[1:]
            if not lines:
                continue
        if cur is None:
            continue
        p = " ".join(x.strip() for x in lines)
        if p.startswith(("|", "(", ">", "Source : ", "_(")) or p.strip() == "[...]":
            continue
        paras.append(p)
    if cur:
        out.append((cur, paras))
    return out


def check_catala(impl, errors):
    n = 0
    for f in catala_files():
        if is_types(f):
            if re.search(r"^### Version", open(f, encoding="utf-8").read(), re.M):
                errors.append(f"{rel(f)}: a file of types quotes no text")
            continue
        if f not in impl:
            errors.append(f"{rel(f)}: no article of the texts of eu.py sits here")
            continue
        text, a = impl[f]
        spans = {}
        for k, (v, body) in enumerate(a["versions"]):
            nxt = a["versions"][k + 1][0][0] if k + 1 < len(a["versions"]) else None
            spans[v[1]] = (iso(v[0]), iso(nxt) if nxt else None, body)
        held = []
        for m, paras in sections(f):
            if isinstance(m, tuple):
                errors.append(f"{rel(f)}: malformed version heading: {m[1]}")
                continue
            if m.re is NOTE:
                title, celex = m.groups()
                if not a["note"] or a["note"][0] != celex:
                    errors.append(f"{rel(f)}: CELEX {celex} is no notice held with this article")
                    continue
                body = norm(a["note"][2])
                for p in paras:
                    if norm(p) not in body:
                        errors.append(f"{rel(f)}: {celex}: not in the notice: {p[:90]}...")
                continue
            start, end, celex = m.groups()
            if celex not in spans:
                errors.append(f"{rel(f)}: CELEX {celex} is no version of this article")
                continue
            s, e, body = spans[celex]
            if (s, e) != (start, end):
                errors.append(f"{rel(f)}: {celex}: the source says {s} -> {e or 'today'}, the heading says {start} -> {end or 'today'}")
            nbody = norm(body)
            for p in paras:
                if norm(p) not in nbody:
                    errors.append(f"{rel(f)}: {celex}: not in the text of this version: {p[:90]}...")
            held.append(s)
            n += 1
        if not held:
            errors.append(f"{rel(f)}: no version heading")
            continue
        last = max(held)
        for celex, (s, _e, _) in spans.items():
            if s > last:
                errors.append(f"{rel(f)}: version {celex} from {s} is not held (the text changed: add it to the rule)")
    return n


def cmd_check(args):
    want, impl = plan()
    errors = []
    n = check_catala(impl, errors)
    errors += placeholder_errors(catala_files())
    for p in out_of_sync(want, generated_files()):
        errors.append(f"{rel(p)}: not what sync writes (run eu.py sync)")
    print(f"eu: {len(catala_files())} files in Catala, {n} versions checked; {len(want)} files compared with the texts")
    for e in errors:
        print("error:", e)
    sys.exit(1 if errors else 0)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = a.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch")
    sub.add_parser("sync")
    sub.add_parser("check")
    i = sub.add_parser("implement")
    i.add_argument("file")
    i.add_argument("--since", default=SINCE, help="hold the versions in force on this day or later")
    args = a.parse_args()
    {"fetch": cmd_fetch, "sync": cmd_sync, "check": cmd_check, "implement": cmd_implement}[args.cmd](args)


if __name__ == "__main__":
    main()
