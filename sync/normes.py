#!/usr/bin/env python3
"""The accounting standards (normes comptables) of the Autorité des normes
comptables (ANC), laid out like the codes: one folder per heading, one
Markdown file per article, with the text of the regulation in force.

  normes.py sync      write normes/ from the ANC texts
  normes.py check     check normes/ is what sync writes
  normes.py implement normes/.../article_214_13.md
                      turn an article into an article in Catala (Pcg_214_13)

The ANC regulations are not in LEGI: the source is the ANC's own consolidated
texts (www.anc.gouv.fr), as PDF files in ~/legal-data/anc/pdf (or ANC_DIR).
law-tools/sync/anc_lines.sh (macos/anc_lines.swift) turns each PDF into lines tagged with their colour,
~/legal-data/anc/lines/<file>.tsv: in the ANC collections (recueils), black
text is the regulation, blue text is the ANC's commentary (doctrine, not
binding), grey is page furniture. Each line also has its box on the page:
paragraphs are found from gaps, short lines and sentence ends, and rows of
several cells become Markdown tables. Each article file holds the regulation
text, then the commentary that follows it in the collection, under its own
heading.

check also compares the words of each article, in order, with those of its
PDF lines, so a change to the layout code cannot drop or reorder text. Black
lines outside any article (texts of other codes quoted before a regulation,
in the collections) are counted by sync, not written.
"""
import argparse
import collections
import json
import os
import re
import sys
import textwrap

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from law import folder_name  # noqa: E402
from lib import markdown  # noqa: E402
from lib.files import files_under, out_of_sync, remove_empty_dirs, write_changed  # noqa: E402
from lib.paths import ROOT, rel  # noqa: E402
from lib.pdflines import read_tsv  # noqa: E402
from lib.summary import PLACEHOLDER, placeholder_errors  # noqa: E402
from lib.text import ascii_slug  # noqa: E402

NORMES = os.path.join(ROOT, "normes")
ANC_DIR = os.environ.get("ANC_DIR", os.path.expanduser("~/legal-data/anc"))

# One entry per regulation. pages: the body (after the table of contents).
SOURCES = [
    {
        "folder": "reglement_2014_03",
        "title": "Règlement ANC n° 2014-03 du 5 juin 2014 relatif au plan comptable général",
        "short": "PCG (règlement ANC n° 2014-03)",
        "in_force": "2026-01-01",
        "file": "PCG--1er-janvier-2026",
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/recueil/2026/PCG--1er-janvier-2026.pdf",
        "doctrine": "Recueil-PCG-Janvier-2026-2-",
        "doctrine_url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/recueil/2026/Recueil-PCG-Janvier-2026-2-.pdf",
        "first_page": 9,
        "footer": r"^Version 1er janvier 2026 Page \d+ sur \d+$|^AU 1ER JANVIER 2026$",
        "doctrine_footer": r"^RECUEIL DES NORMES COMPTABLES FRAN[ÇC]AISES$|^Version du 1er janvier 2026 \d+$",
        "pending": ["règlement ANC n° 2026-01 (crypto-actifs)", "règlement ANC n° 2026-03", "règlement ANC n° 2026-04 (impôt sur les bénéfices, article 515-1)"],
    },
    {
        "folder": "reglement_2014_07",
        "title": "Règlement ANC n° 2014-07 du 26 novembre 2014 relatif aux comptes des entreprises du secteur bancaire",
        "short": "Règlement ANC n° 2014-07 (secteur bancaire)",
        "in_force": "2025-01-01",
        "file": "RECUEIL_BANQUE-2025",
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/Reglements/Recueils/Recueils%20bancaires/2025/RECUEIL_BANQUE-2025.pdf",
        "inline_doctrine": True,
        "first_page": 9,
        "footer": r"^Version 1er janvier 2025 Page \d+ sur \d+$",
        "pending": ["règlement ANC n° 2026-02 (crypto-actifs)"],
    },
    {
        "folder": "reglement_2015_11",
        "title": "Règlement ANC n° 2015-11 du 26 novembre 2015 relatif aux comptes annuels des entreprises d'assurance",
        "short": "Règlement ANC n° 2015-11 (assurance)",
        "in_force": "2025-01-01",
        "file": "Assurance-Recueil-2025",
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/recueil/Assurance-Recueil-2025.pdf",
        "inline_doctrine": True,
        "first_page": 9,
        "footer": r"^RECUEIL DES NORMES COMPTABLES / ASSURANCE$",
        "pending": ["règlement ANC n° 2026-05 (en cours d'homologation)"],
    },
    {
        "folder": "reglement_2020_01",
        "title": "Règlement ANC n° 2020-01 du 9 octobre 2020 relatif aux comptes consolidés",
        "short": "Règlement ANC n° 2020-01 (comptes consolidés)",
        "in_force": "2026-01-01",
        "file": "REGLT-2020_01-VERSION-RECUEIL2026",
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/recueil/REGLT-2020_01-VERSION-RECUEIL2026.pdf",
        "inline_doctrine": True,
        "first_page": 7,
        "footer": r"^Règlement ANC n°2020-01 (consolidé )?au 1er janvier 2026 page n°\d+/\d+$",
    },
    {
        "folder": "recueil_gestion_actifs",
        "title": "Recueil des normes comptables du secteur de la gestion d'actifs (règlements ANC n° 2020-07, 2021-09, 2016-02, 2016-03 et 2024-06)",
        "short": "Gestion d'actifs",
        "in_force": "2026-01-01",
        "file": "RECUEIL_GESTION-ACTIFS-2026",
        "several_regulations": True,
        "kinds": ["partie", "livre", "tome", "titre", "chapitre", "section", "sous-section", "paragraphe", "sous-paragraphe"],
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/Plans%20comptables/2026/RECUEIL_GESTION-ACTIFS-2026.pdf",
        "inline_doctrine": True,
        "first_page": 8,
        "footer": r"^RECUEIL DES NORMES COMPTABLES / SECTEUR DE LA GESTION D’ACTIFS$|^Version du 1er janvier 2026 \d+$",
    },
    {
        "folder": "recueil_secteur_non_lucratif",
        "title": "Recueil des normes comptables du secteur non lucratif (règlement ANC n° 2018-06 et règlements applicables aux entités du secteur)",
        "short": "Secteur non lucratif",
        "in_force": "2026-01-01",
        "file": "Recueil-non-lucratif-2026",
        "several_regulations": True,
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/Reglements/Recueils/Recueil_Secteur-non-lucratif/2026/Recueil-non-lucratif-2026.pdf",
        "inline_doctrine": True,
        "first_page": 9,
        "footer": r"^RECUEIL DES NORMES COMPTABLES / SECTEUR NON LUCRATIF$|^Version du 1er janvier 2026 \d+$",
    },
    {
        "folder": "reglement_2026_01",
        "title": "Règlement ANC n° 2026-01 du 9 janvier 2026 relatif aux crypto-actifs et assimilés, modifiant les règlements ANC n° 2014-03 et 2018-06",
        "short": "Règlement ANC n° 2026-01",
        "in_force": "homologué par arrêté du 12 août 2026",
        "file": "REGLT_2026_01_JO-site",
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/Reglements/2026/2026%20homologu%C3%A9/REGLT_2026_01_JO-site.pdf",
        "plain_articles": True,
        "first_page": 1,
        "footer": r"^page n°\d+/\d+$|^AUTORITÉ$|^DES NORMES COMPTABLES$",
    },
    {
        "folder": "reglement_2026_02",
        "title": "Règlement ANC n° 2026-02 du 9 janvier 2026 modifiant le règlement ANC n° 2014-07 relatif aux comptes des entreprises du secteur bancaire",
        "short": "Règlement ANC n° 2026-02",
        "in_force": "homologué par arrêté du 12 août 2026",
        "file": "REGLT_2026_02_JO-site",
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/Reglements/2026/2026%20homologu%C3%A9/REGLT_2026_02_JO-site.pdf",
        "plain_articles": True,
        "first_page": 1,
        "footer": r"^page n°\d+/\d+$|^AUTORITÉ$|^DES NORMES COMPTABLES$",
    },
    {
        "folder": "reglement_2026_03",
        "title": "Règlement ANC n° 2026-03 du 6 mars 2026 modifiant divers règlements de l'ANC",
        "short": "Règlement ANC n° 2026-03",
        "in_force": "homologué par arrêté du 12 août 2026",
        "file": "2026_03-JO",
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/Reglements/2026/2026%20homologu%C3%A9/2026_03-JO.pdf",
        "plain_articles": True,
        "first_page": 1,
        "footer": r"^page n°\d+/\d+$|^AUTORITÉ$|^DES NORMES COMPTABLES$",
    },
    {
        "folder": "reglement_2026_04",
        "title": "Règlement ANC n° 2026-04 du 4 mai 2026 modifiant le règlement ANC n° 2014-03 relatif au plan comptable général",
        "short": "Règlement ANC n° 2026-04",
        "in_force": "homologué par arrêté du 12 août 2026",
        "file": "REGLT_2026_04_JO-SITE",
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/Reglements/2026/2026%20homologu%C3%A9/REGLT_2026_04_JO-SITE.pdf",
        "plain_articles": True,
        "first_page": 1,
        "footer": r"^page n°\d+/\d+$|^AUTORITÉ$|^DES NORMES COMPTABLES$",
    },
    {
        "folder": "reglement_2026_05",
        "title": "Règlement ANC n° 2026-05 du 19 novembre 2026 modifiant le règlement ANC n° 2015-11 relatif aux comptes annuels des entreprises d'assurance",
        "short": "Règlement ANC n° 2026-05",
        "in_force": "en cours d'homologation",
        "file": "REGLT_2026_05_-JO-SITE",
        "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/Reglements/2026/REGLT_2026_05_-JO-SITE.pdf",
        "plain_articles": True,
        "first_page": 1,
        "footer": r"^page n°\d+/\d+$|^AUTORITÉ$|^DES NORMES COMPTABLES$",
    },
]

SOURCES.append({
    "folder": "reglement_2015_04",
    "title": "Règlement ANC n° 2015-04 du 4 juin 2015 relatif aux comptes annuels des organismes de logement social",
    "short": "Règlement ANC n° 2015-04 (logement social)",
    "in_force": "2026-01-01",
    "file": "ANC_2015-04",
    "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/recueil/REGLT-2015-04-recueil-V-2026.pdf",
    "inline_doctrine": True,
    "first_page": 1,
    "footer": r"^Version du 1er janvier 2026$|^Version en vigueur au 1er janvier 2026$|^AUTORIT[ÉE]$|^DES NORMES COMPTABLES$|^\d+$",
})
# The PCG as it stood before règlement ANC n° 2022-06 (fiscal years opened
# before 1 January 2025), from the ANC's consolidation of 1 January 2019: only
# the articles apps need (only), checked like the others against the lines of
# its PDF. Modules Pcg2019_<n>.
SOURCES.append({
    "folder": "reglement_2014_03_2019",
    "title": "Règlement ANC n° 2014-03 du 5 juin 2014 relatif au plan comptable général, version consolidée du 1er janvier 2019 (articles tenus)",
    "short": "PCG (règlement ANC n° 2014-03), version du 1er janvier 2019",
    "in_force": "2019-01-01",
    "file": "PCG_2019",
    "url": "https://www.anc.gouv.fr/files/anc/files/1_Normes_fran%C3%A7aises/Reglements/Recueils/PCG_Janvier2019/PCG_2019.pdf",
    "first_page": 9,
    "footer": r"^PLAN COMPTABLE GENERAL VERSION CONSOLIDEE$|^Version du 1er janvier 2019$",
    "only": ["932-1", "944-40", "944-41"],
})
# The other regulations from 2018, as published (most amend a regulation
# above, whose consolidated version already includes them): one entry each
# in data/anc_reglements.json, written from the first page of their PDF.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "anc_reglements.json"), encoding="utf-8") as _f:
    SOURCES.extend(json.load(_f))

KINDS = ["partie", "tome", "livre", "titre", "chapitre", "section", "sous-section", "paragraphe", "sous-paragraphe"]
HEADING = re.compile(
    r"^(PARTIE|Partie|TOME|Tome|LIVRE|Livre|TITRE|Titre|CHAPITRE|Chapitre|SECTION|Section|SOUS-SECTION|Sous-section|Paragraphe|PARAGRAPHE|Sous-paragraphe)"
    r"\s+([IVXLC]+|\d+|premier|unique|préliminaire)\b(\s+bis)?\s*(?:[:–—-]\s*(.*))?$"
)
# "Article 1er", "Art. 2": regulations numbered plainly (amending ones).
PLAIN_ARTICLE = re.compile(r"^Art(?:icle|\.)?\s*(\d{1,2})(?:er)?\b\.?\s*(?:[:–-]\s*)?(.*)$")
ARTICLE = re.compile(r"^Art(?:icle|\.)?\s*(\d{3,4}\s*-\s*\d+(?:\s*-\s*\d+)?(?:\s+(?:bis|ter|quater))?)\b\.?\s*(.*)$")
LONE_MARKER = re.compile(r"^(?:[•▪◦·o\-–—]|\(?[0-9a-zA-Z]{1,3}[)°.]|[IVX]+\s?[-–.])$")
TOC = re.compile(r"\.{4,}\s*\d+\s*$")
BULLET = re.compile(r"^(?:[•▪◦·o]\s|[-–—]\s|\(?[0-9a-z]{1,3}[)°.]\s|[IVX]+\s?[-–.]\s)")
# A line of the chart of accounts ("101 Capital", "CLASSE 1 : ...") is its own paragraph.
ACCOUNT = re.compile(r"^(?:\d{2,8}\s+[A-ZÉÈÀÂÎÔ«(]|CLASSE \d)")


def read_lines(name):
    path = os.path.join(ANC_DIR, "lines", name + ".tsv")
    if not os.path.exists(path):
        sys.exit(f"{path} missing: run law-tools/sync/anc_lines.sh first (PDF files from www.anc.gouv.fr in ANC_DIR/pdf)")
    return read_tsv(path)


def article_num(s):
    return re.sub(r"\s+", " ", re.sub(r"\s*-\s*", "-", s)).strip()


def parse(lines, src, footer, keep_doctrine=False, left_out=None):
    """[(headings, num, title, text lines, doctrine lines, page)] in order.
    Black lines that belong to no article go to left_out, if given."""
    foot = re.compile(footer)
    stack = []  # [(kind index, label)]
    arts = []
    cur = None
    heading = None  # (kind index, label, style) while a heading may continue
    article_re = PLAIN_ARTICLE if src.get("plain_articles") else ARTICLE
    # Page furniture (footers, table of contents) is matched on whole rows.
    skip = set()
    for r in rows(lines):
        t = " ".join(c.text for c in r)
        if foot.search(t) or TOC.search(t):
            skip |= set(r)
    for ln in lines:
        page, cls, bold, size, text = ln.page, ln.cls, ln.bold, ln.size, ln.text
        if page < src["first_page"] or page > src.get("last_page", 10**6) or not text or ln in skip or foot.search(text) or TOC.search(text) \
                or text == "￼" or (cls == "G" and re.fullmatch(r"\d+", text)):
            continue
        h = HEADING.match(text)
        a = article_re.match(text)
        # A heading's next line, in the same style (colour, weight, size):
        # its title goes on. Body text is smaller than headings.
        dangling = heading and re.search(r"\b(de|des|du|et|à|aux|au|la|le|les|en|sur|pour|par|d’|l’|d'|l')$", heading[1])
        if heading and not h and not a and (dangling or (cls, bold, size) == heading[2] and (bold or size > 10.5 or cls != "N")):
            k, label = heading[0], heading[1] + " " + text
            stack[-1] = (k, label)
            heading = (k, label, heading[2])
            continue
        heading = None
        if h and not src.get("plain_articles") and (size > 10.5 or bold or cls != "D"):
            kinds = src.get("kinds", KINDS)
            k = kinds.index(h.group(1).lower()) if h.group(1).lower() in kinds else KINDS.index(h.group(1).lower())
            stack = [s for s in stack if s[0] < k]
            label = text
            stack.append((k, label))
            heading = (k, label, (cls, bold, size))
            cur = None
            continue
        if a and cls == "N":
            num = article_num(a.group(1))
            rest = a.group(2).strip()
            cur = {"headings": [l for _, l in stack], "num": num, "title": rest if bold else "",
                   "text": [] if bold or not rest else [ln._replace(text=rest)], "doctrine": [], "page": page}
            arts.append(cur)
            continue
        if cur is None:
            if cls == "N" and left_out is not None:
                left_out.append(ln)
            continue
        if cls == "D":
            if keep_doctrine:
                cur["doctrine"].append(ln)
        elif cls == "N":
            cur["text"].append(ln)
    return arts


def rows(lines):
    """Group lines into rows: the cells of a table row share their top."""
    out = []
    for ln in lines:
        if out and ln.page == out[-1][0].page and abs(ln.top - out[-1][0].top) < 3 and ln.x0 > out[-1][-1].x0:
            out[-1].append(ln)
        else:
            out.append([ln])
    # A list marker set apart by a tab ("•", "o", "1°", "a)") is not a cell.
    for r in out:
        while len(r) > 1 and LONE_MARKER.match(r[0].text):
            r[0:2] = [r[1]._replace(text=r[0].text + " " + r[1].text, x0=r[0].x0)]
    return out


def new_paragraph(prev, ln, right):
    """Does ln start a paragraph after prev? Yes for list items, lines of the
    chart of accounts, after a blank gap, and for a capital after a line that
    ends a sentence or stops well before the right margin (a title)."""
    if BULLET.match(ln.text) or ACCOUNT.match(ln.text) or ACCOUNT.match(prev.text):
        return True
    if ln.page == prev.page and ln.top - prev.bottom > 0.6 * ln.size:
        return True
    if not re.match(r"[«\"(]?\s?[A-ZÀ-ÖØ-Þ0-9]", ln.text):
        return False
    return bool(re.search(r"[.:;!?»]$", prev.text)) or prev.x1 < right - 80


def table(block):
    """A Markdown table from rows of cells. Columns are the spans that cells
    overlap (numbers are aligned right, text left); a cell that spans several
    columns (a header) goes in the one it overlaps most."""
    cols = []  # [x0, x1]
    for c in sorted((c for r in block for c in r), key=lambda c: c.x1 - c.x0):
        hit = [k for k in cols if c.x0 < k[1] + 2 and c.x1 > k[0] - 2]
        if not hit:
            cols.append([c.x0, c.x1])
        elif len(hit) == 1:
            hit[0][0], hit[0][1] = min(hit[0][0], c.x0), max(hit[0][1], c.x1)
    cols.sort()

    def overlap(c, k):
        return min(c.x1, k[1]) - max(c.x0, k[0])

    grid = []
    for r in block:
        cells = [""] * len(cols)
        for c in r:
            i = max(range(len(cols)), key=lambda i: overlap(c, cols[i]))
            cells[i] = (cells[i] + " " + c.text).strip()
        grid.append([c.replace("|", "\\|") for c in cells])
    return markdown.table(grid)


def blocks(lines, right):
    """Markdown blocks (paragraphs and tables) from PDF lines. Rows of several
    cells, two or more in a row (with any one-cell rows between them), make a
    table; the other lines join into paragraphs."""
    rs = rows(lines)
    multi = [i for i, r in enumerate(rs) if len(r) > 1]
    in_table = set()
    i = 0
    while i < len(multi):
        j = i
        # One-cell rows between two rows of cells, close below each other, stay in the table.
        while j + 1 < len(multi) and multi[j + 1] - multi[j] <= 3 and rs[multi[j + 1]][0].page == rs[multi[j]][0].page:
            j += 1
        if j > i:
            in_table |= set(range(multi[i], multi[j] + 1))
        i = j + 1
    out = []  # [(kind, value)]: ("p", [lines]) or ("t", [rows])
    for k, r in enumerate(rs):
        if k in in_table:
            if out and out[-1][0] == "t" and k - 1 in in_table:
                out[-1][1].append(r)
            else:
                out.append(("t", [r]))
            continue
        for ln in r:
            if out and out[-1][0] == "p" and not new_paragraph(out[-1][1][-1], ln, right):
                out[-1][1].append(ln)
            else:
                out.append(("p", [ln]))
    res = []
    for kind, v in out:
        if kind == "t":
            res.append(("t", table(v)))
            continue
        t = ""
        for ln in v:
            # A word cut by a hyphen at the end of a line goes on without a space.
            t = t + ln.text if t.endswith("-") and not t.endswith(" -") else (t + " " + ln.text).strip()
        res.append(("p", t))
    return res


def doctrine_text(lines, right):
    """Commentary: its titles ("IR 3 - ...", in bold in the PDF) in bold."""
    out, run = [], []
    for ln in lines + [None]:
        if ln is not None and not ln.bold:
            run.append(ln)
            continue
        if run:
            out.append(wrap(blocks(run, right)))
            run = []
        if ln is not None:
            if out and out[-1].startswith("**") and not out[-1].endswith(":**"):
                out[-1] = out[-1][:-2] + " " + ln.text + "**"
            else:
                out.append(f"**{ln.text}**")
    return "\n\n".join(out)


def wrap(bs):
    return "\n\n".join(v if kind == "t" else textwrap.fill(v, 78, break_long_words=False, break_on_hyphens=False) for kind, v in bs)


def right_margin(lines):
    """The right edge of full lines of text: the most common one."""
    c = collections.Counter(round(ln.x1) for ln in lines if ln.cls == "N" and len(ln.text) > 40)
    return c.most_common(1)[0][0] if c else 520


def heading_folder(label):
    """'Titre I – Objet et principes' -> folder_name('Titre I : Objet et principes')."""
    m = HEADING.match(label)
    if m:
        kind = m.group(1).capitalize() if m.group(1).isupper() else m.group(1)
        return folder_name(f"{kind} {m.group(2)}{m.group(3) or ''} : {m.group(4) or ''}".strip(" :"))
    return folder_name(label)


def clean_heading(label):
    m = HEADING.match(label)
    if not m:
        return label
    kind = m.group(1).capitalize() if m.group(1).isupper() else m.group(1)
    rest = (m.group(4) or "").strip()
    return f"{kind} {m.group(2)}{m.group(3) or ''}" + (f" : {rest}" if rest else "")


def plan(srcs):
    out = {}
    folders = {}

    def folder(p):
        return folders.setdefault(p, {"title": None, "dirs": set(), "articles": []})

    summary = []
    altered = []
    order = [0]  # articles and folders follow the order of the documents
    for src in srcs:
        lines = read_lines(src["file"])
        right = right_margin(lines)
        left_out = []
        arts = parse(lines, src, src["footer"], keep_doctrine=src.get("inline_doctrine", False), left_out=left_out)
        if src.get("only"):
            arts = [a for a in arts if a["num"] in src["only"]]
            left_out = []
        doctrine = {}
        if src.get("doctrine"):
            dsrc = dict(src, first_page=1)
            dlines = read_lines(src["doctrine"])
            dright = right_margin(dlines)
            for d in parse(dlines, dsrc, src["doctrine_footer"], keep_doctrine=True):
                doctrine.setdefault(d["num"], []).extend(d["doctrine"])
        root = os.path.join(NORMES, "anc", src["folder"])
        folder(os.path.join(NORMES, "anc"))["title"] = "Autorité des normes comptables"
        folder(os.path.join(NORMES, "anc"))["dirs"].add(root)
        folder(root)["title"] = src["title"]
        seen, repealed = set(), 0
        if not src.get("several_regulations"):
            # One regulation: a number is one article. A summary table that
            # lists article numbers (PCG, page 94) is not: keep the longest.
            best = {}
            for a in arts:
                if sum(len(ln.text) for ln in a["text"]) > sum(len(ln.text) for ln in best[a["num"]]["text"]) if a["num"] in best else True:
                    best[a["num"]] = a
            arts = [a for a in arts if best[a["num"]] is a]
        for a in arts:
            body = blocks(a["text"], right)
            if not body or re.fullmatch(r"\(?abrogé\)?\.?", " ".join(v for _, v in body).strip(), re.I) or a["title"].lower().startswith("abrogé"):
                repealed += 1
                continue
            # The words of the article, in order, are those of its PDF lines.
            if words(" ".join(v for _, v in body)) != words(" ".join(ln.text for ln in a["text"])):
                altered.append(f"{src['folder']} article {a['num']}")
            d = root
            for h in a["headings"]:
                child = os.path.join(d, heading_folder(h))
                folder(d)["dirs"].add(child)
                folder(child)["title"] = clean_heading(h)
                d = child
            if (d, a["num"]) in seen:
                continue
            seen.add((d, a["num"]))
            f = os.path.join(d, f"article_{ascii_slug(a['num'])}.md")
            catala = f[:-3] + ".catala_fr"
            crumbs = " ; ".join(clean_heading(h) for h in a["headings"])
            title = f"## {src['short']}, article {a['num']}" + (f" : {a['title']}" if a["title"] else "")
            text = [title, ""]
            if crumbs:
                text += [f"_{crumbs}_", ""]
            version = f"Version en vigueur au {src['in_force']}" if re.fullmatch(r"\d{4}-\d\d-\d\d", src["in_force"]) else f"Version publiée, {src['in_force']}"
            text += [f"### {version} | Autorité des normes comptables, www.anc.gouv.fr, {src['file']}.pdf, page {a['page']}", "", wrap(body)]
            com = a["doctrine"] if src.get("inline_doctrine") else doctrine.get(a["num"], [])
            if com:
                text += ["", "### Commentaires de l'ANC (doctrine, non réglementaire)", "",
                         f"_Recueil des normes comptables, {src.get('doctrine') or src['file']}.pdf._", "", doctrine_text(com, right if src.get("inline_doctrine") else dright)]
            if os.path.exists(catala):
                # Written in Catala: the .catala_fr replaces the .md and must quote the regulation's text.
                IN_CATALA[catala] = wrap(body)
                f = catala
            else:
                out[f] = "\n".join(text) + "\n"
            order[0] += 1
            folder(d)["articles"].append((order[0], a["num"], f))
        summary.append((src, len(seen), repealed, sum(1 for a in arts if a["doctrine"]) if src.get("inline_doctrine") else sum(1 for _, n in seen if doctrine.get(n)), left_out))

    counts = {}

    def count(p):
        if p not in counts:
            counts[p] = len(folders[p]["articles"]) + sum(count(c) for c in folders[p]["dirs"])
        return counts[p]

    first = {}

    def key(p):
        if p not in first:
            ks = [k if isinstance(k, list) else [k] for k, _, _ in folders[p]["articles"]] + [key(c) for c in folders[p]["dirs"]]
            first[p] = min(ks) if ks else [10**9]
        return first[p]

    for p, fo in folders.items():
        lines = [f"# {fo['title']}", "", f"{count(p)} article{'s' if count(p) > 1 else ''}. Written by `python3 -I law-tools/sync/normes.py sync`: do not edit."]
        if p == os.path.join(NORMES, "anc"):
            lines += ["", "Regulations of the Autorité des normes comptables, consolidated by the ANC.", "Their text is not in LEGI: the source is the ANC's own consolidated version."]
        for src, n, rep, com, _ in summary:
            if p == os.path.join(NORMES, "anc", src["folder"]):
                lines += ["", (f"Consolidated version in force on {src['in_force']}" if src['in_force'][:1].isdigit() else f"Text as published ({src['in_force']})") + f", from the ANC: [{src['file']}.pdf]({src['url']})."
                          + (f" Commentary (doctrine, not binding) from [{src['doctrine']}.pdf]({src['doctrine_url']})." if src.get("doctrine") else ""),
                          f"{n} articles in force, {rep} repealed articles left out, {com} with commentary."]
                if src.get("pending"):
                    lines += ["", "Amended later, not yet in this version: " + ", ".join(src["pending"]) + "."]
        if fo["dirs"]:
            lines += ["", "## Subdivisions", ""]
            for c in sorted(fo["dirs"], key=lambda c: (key(c), c)):
                lines.append(f"- [{folders[c]['title']}]({os.path.basename(c)}/README.md): {count(c)} articles")
        if fo["articles"]:
            lines += ["", "## Articles", ""]
            for _, num, f in sorted(fo["articles"]):
                if f.endswith(".catala_fr"):
                    m = re.match(r"^> Module (\S+)", open(f).readline())
                    lines.append(f"- [Article {num}]({os.path.basename(f)}): in Catala, module {m.group(1) if m else '?'}")
                else:
                    lines.append(f"- [Article {num}]({os.path.basename(f)})")
        out[os.path.join(p, "README.md")] = "\n".join(lines) + "\n"
    top = ["# Normes", "", "Standards that are not in the codes, laid out like them: one folder per", "heading, one file per article. Written by `python3 -I law-tools/sync/normes.py sync`: do not edit.", "",
           "- [Autorité des normes comptables](anc/README.md): accounting standards, " + f"{count(os.path.join(NORMES, 'anc'))} articles"]
    out[os.path.join(NORMES, "README.md")] = "\n".join(top) + "\n"
    return out, summary, altered


def words(t):
    return re.findall(r"\w+", t.replace("\\|", " "))


IN_CATALA = {}


def unquoted(path, body):
    """Paragraphs of the regulation's text an article in Catala does not quote word for word."""
    text = re.sub(r"```.*?```", "\n\n", open(path).read(), flags=re.S)
    flat = " ".join(text.split())
    return [p for p in re.split(r"\n\s*\n", body) if " ".join(p.split()) not in flat]


def existing():
    return set(files_under(NORMES, ".md"))


def cmd_sync(args):
    want, summary, altered = plan(SOURCES)
    written = write_changed(want)
    removed = existing() - set(want)
    for p in removed:
        os.remove(p)
    remove_empty_dirs(NORMES)
    for src, n, rep, com, left in summary:
        print(f"{src['folder']}: {n} articles, {rep} repealed left out, {com} with commentary, {len(left)} lines outside any article")
    for a in altered:
        print("error: words of", a, "differ from its PDF lines")
    print(f"{written} files written, {len(removed)} removed")


def module_prefix(path):
    """Module names are global in Catala: Pcg_214_13 for the PCG, Anc201407_1121_1 for another regulation."""
    reg = os.path.relpath(path, os.path.join(NORMES, "anc")).split(os.sep)[0]
    if reg == "reglement_2014_03_2019":
        return "Pcg2019"
    return "Pcg" if reg == "reglement_2014_03" else "Anc" + re.sub(r"[^0-9a-z]", "", reg.replace("reglement_", "").replace("recueil_", ""))


def cmd_implement(args):
    """Turns an article of normes/ into an article in Catala: its text, a
    module heading, empty declarations and a Tests section to fill in."""
    md = os.path.abspath(args.article)
    if not (md.startswith(NORMES + os.sep) and os.path.basename(md).startswith("article_") and md.endswith(".md")):
        sys.exit("give the article_<number>.md of an article under normes/")
    out = md[:-3] + ".catala_fr"
    if os.path.exists(out):
        sys.exit(f"{rel(out)} exists")
    num = os.path.basename(md)[len("article_"):-3]
    name = f"{module_prefix(md)}_{num}"
    text = open(md).read().rstrip()
    regulation, _, doctrine = text.partition("\n### Commentaires de l'ANC")
    head, _, version = regulation.partition("\n### ")
    body = f"""> Module {name}

{head.rstrip()}

{PLACEHOLDER} (Dire aussi ce que
l'article laisse à l'appréciation.)

```catala-metadata
déclaration champ d'application À_écrire:
  résultat fait contenu booléen
```

```catala
champ d'application À_écrire:
  définition fait égal à faux
```

### {version.rstrip()}
"""
    if doctrine:
        body += f"\n### Commentaires de l'ANC{doctrine.rstrip()}\n"
    body += "\n### Tests\n"
    open(out, "w").write(body)
    os.remove(md)
    print(rel(out))
    print("Next: declare the scopes, write the code and the #[test] scopes; then normes.py sync and law.py sync (modules/ links).")


def cmd_check(args):
    want, _, altered = plan(SOURCES)
    stale = out_of_sync(want, existing())
    for p in stale[:20]:
        print("error:", rel(p), "is not what sync writes")
    for p, body in sorted(IN_CATALA.items()):
        for para in unquoted(p, body):
            stale.append(p)
            print("error:", rel(p), "does not quote:", para[:80])
    for a in altered:
        print("error: words of", a, "differ from its PDF lines")
    for e in placeholder_errors(files_under(NORMES, ".catala_fr")):
        stale.append(e)
        print("error:", e)
    print(f"normes: {len(want)} files compared with the ANC texts, the words of each article with its PDF lines; {len(IN_CATALA)} articles in Catala quote their text")
    sys.exit(1 if stale or altered else 0)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = a.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync").set_defaults(fn=cmd_sync)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    i = sub.add_parser("implement", help="turn normes/.../article_<n>.md into an article in Catala")
    i.add_argument("article")
    i.set_defaults(fn=cmd_implement)
    args = a.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
