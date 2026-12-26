"""List of accounts of the PCG (règlement ANC n° 2014-03, article 1121-1),
read from the text of the article: the numbers go to the Catala module
Pcg_1121_1 (its code block "Comptes de la liste"), the numbers and their
labels to src/plan-comptable.ts (src/api/comptabilite/pcg-plan-de-comptes.ts
before @kledg/law 0.55), with class 8, which the list does not hold, read
from articles 1111-1, 1231-80, 1231-88 and 1231-89. Neither is written by
hand.

  python3 -I law-tools/sync/pcg_comptes.py sync    writes both from the text
  python3 -I law-tools/sync/pcg_comptes.py check   fails when they differ from it

How the text is read (normes/ holds the list as the ANC's PDF lays it out:
tables rebuilt from the cells, or lines): each line or table row is cut
into cells; a cell "512" waits for its label in the next cell; a cell
"5121 Comptes en euros" is a number and its label; a cell without a number
continues the label of the account before it (a label cut by the page
layout); "CLASSE n : ..." names a class; "471 à 473 Comptes d'attente"
gives one account per number of the range; "61/62 Autres charges externes"
is a heading over two accounts, not an account.

The italics of the PDF (accounts whose use is optional: the minimal plan is
the accounts printed in normal type) are not in the text: they are read
from ~/legal-data/anc/styles/<file>.tsv (or ANC_DIR), written by
law-tools/sync/anc_styles.sh from the ANC's PDF, the style of each number in the
order of the list. They go to the Catala block as `comptes_en_italiques`.

The same for the list before règlement ANC n° 2022-06 (fiscal years opened
from 1 January 2019 to 31 December 2024): PCG article 932-1, ANC
consolidation of 1 January 2019 (normes/anc/reglement_2014_03_2019, module
Pcg2019_932_1), where bold is the système abrégé, normal type and bold the
système de base, italics the accounts the système développé adds; and the
three accounts règlement ANC n° 2020-05 (article 6) inserts, in italics in
the ANC's collection of 2022. Its text is read as a flow: "1011 - Capital
souscrit - non appelé", a number then a dash, starts an account.
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib.files import differs  # noqa: E402
from lib.paths import ROOT, rel  # noqa: E402

ARTICLE = os.path.join(ROOT, "normes/anc/reglement_2014_03/livre_4/titre_11/chapitre_2/article_1121_1.catala_fr")
TS = os.path.join(ROOT, "src/plan-comptable.ts")
if not os.path.exists(TS):
    TS = os.path.join(ROOT, "src/api/comptabilite/pcg-plan-de-comptes.ts")
BEGIN = "```catala\n# Comptes de la liste"
PER_LINE = 12
ANC_DIR = os.environ.get("ANC_DIR", os.path.expanduser("~/legal-data/anc"))
STYLES_2026 = ("PCG--1er-janvier-2026", 133, 149)
ARTICLE_2019 = os.path.join(ROOT, "normes/anc/reglement_2014_03_2019/livre_4/titre_9/chapitre_3/section_2/article_932_1.catala_fr")
STYLES_2019 = ("PCG_2019", 171, 192)
REGLEMENT_2020_05 = os.path.join(ROOT, "normes/anc/reglement_2020_05/article_6.md")
# Règlement ANC n° 2020-05, article 6: (account inserted, label, after),
# with the numbers its article 9 gives (5203 became 523). In italics in the
# ANC's collection of 1 January 2022, pages 528 and 530.
INSERTED_2020_05 = [("4786", "Différences d’évaluation – ACTIF", "478"),
                    ("4787", "Différences d’évaluation – PASSIF", "47862"),
                    ("524", "Jetons empruntés", "523")]
# Class 8, which the list of article 1121-1 does not hold: its name in the
# cadre comptable (article 1111-1) and the accounts articles 1231-80, 1231-88
# and 1231-89 name, with the labels these articles give them.
CADRE = os.path.join(ROOT, "normes/anc/reglement_2014_03/livre_4/titre_11/chapitre_1/article_1111_1.catala_fr")
CLASS_8 = [os.path.join(ROOT, f"normes/anc/reglement_2014_03/livre_4/titre_12/chapitre_3/article_1231_{n}.catala_fr") for n in ("80", "88", "89")]
SEP = "\x01"
FURNITURE = re.compile(r"^\s*(PLAN COMPTABLE GENERAL VERSION CONSOLIDEE|RECUEIL DES NORMES COMPTABLES FRAN.AISES|Version|du 1|er|janvier 20\d\d.*)\s*$")


def styles(numbers, name, first, last):
    """{number: "I" | "B" | "N"}: the style the PDF prints each number in,
    found in order in the strings of pages first to last (page furniture
    left out; a number may be cut in two strings)."""
    path = os.path.join(ANC_DIR, "styles", name + ".tsv")
    if not os.path.exists(path):
        sys.exit(f"{path} missing: run law-tools/sync/anc_styles.sh (PDF files from www.anc.gouv.fr in ANC_DIR/pdf)")
    flow, style, k, page_before = [], [], 0, None
    for line in open(path, encoding="utf-8"):
        page, st, text = line.rstrip("\n").split("\t")
        k = k + 1 if page == page_before else 0
        page_before = page
        if not first <= int(page) <= last or k < 8 and (FURNITURE.match(text) or text.strip() == page):
            continue
        flow.append(text + SEP)
        style.extend([st] * (len(text) + 1))
    flow = "".join(flow)
    pos, out = 0, {}
    for n in numbers:
        m = re.compile(r"(?<!\d)" + (SEP + "?").join(n) + "(?!" + SEP + r"?[\d/])").search(flow, pos)
        if not m:
            sys.exit(f"pcg_comptes: account {n} not found in {path}")
        out[n] = style[m.start()]
        pos = m.end()
    return out


def text_of(source):
    """The article's text: its version section, code blocks left out."""
    version = source.split("\n### Version en vigueur", 1)[1].split("\n### Tests", 1)[0]
    return re.sub(r"```.*?```", "", version, flags=re.S)


def parse(text):
    lines = text.split("\n")
    start = next(i for i, line in enumerate(lines) if line.startswith("CLASSE 1"))
    classes, accounts, pending, last = {}, [], None, None
    for line in lines[start:]:
        s = line.strip()
        if not s or re.fullmatch(r"\|?[-| ]+\|?", s):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")] if s.startswith("|") else [s]
        for cell in (c for c in cells if c):
            m = re.fullmatch(r"CLASSE (\d) : (.+)", cell)
            if m:
                classes[m.group(1)] = m.group(2)
                last = None
                continue
            m = re.fullmatch(r"(\d{2,}) à (\d{2,})", cell)
            if m:
                pending = [str(n) for n in range(int(m.group(1)), int(m.group(2)) + 1)]
                continue
            if re.fullmatch(r"\d{2,}", cell):
                pending = [cell]
                continue
            if re.match(r"\d{2,}/\d{2,} ", cell):
                last = None
                continue
            m = re.match(r"(\d{2,}) à (\d{2,}) (.+)", cell)
            if m:
                last = [[str(n), m.group(3)] for n in range(int(m.group(1)), int(m.group(2)) + 1)]
                accounts += last
                pending = None
                continue
            m = re.match(r"(\d{2,})\s+(.+)", cell)
            if m:
                last = [[m.group(1), m.group(2)]]
                accounts += last
                pending = None
                continue
            if pending:
                last = [[n, cell] for n in pending]
                accounts += last
                pending = None
                continue
            if last is None:
                sys.exit(f"pcg_comptes: text without an account: {cell!r}")
            for a in last:
                a[1] += " " + cell
    numbers = [a[0] for a in accounts]
    if len(set(numbers)) != len(numbers):
        sys.exit("pcg_comptes: an account number appears twice")
    for n in numbers:
        if n[0] not in classes:
            sys.exit(f"pcg_comptes: account {n} outside the classes of the list")
        if len(n) > 2 and not any(n[:k] in set(numbers) for k in range(2, len(n))):
            sys.exit(f"pcg_comptes: account {n} has no upper account in the list")
    return classes, accounts


def class_8():
    """(name, [[number, label]]): the name of class 8 in article 1111-1
    ("COMPTES SPECIAUX" over "Classe 8"), and the accounts of articles
    1231-80, 1231-88 and 1231-89 in the order of the texts. A line "80 :
    Engagements" or "8011 Avals, cautions, garanties" is an account and its
    label (a final period left out); a line "801" waits for its label on the
    next line; in the prose, 'compte 88 « Résultat en instance
    d'affectation »' names one. Each number is checked against the code of
    the module of its article."""
    m = re.search(r"\n(COMPTES [A-Z ]+)\n\s*\nClasse 8\n", text_of(open(CADRE).read()))
    if not m:
        sys.exit("pcg_comptes: no name of class 8 in article 1111-1")
    name, accounts = m.group(1).strip(), []
    for path in CLASS_8:
        source = open(path).read()
        code = " ".join(re.findall(r"```catala\n(.*?)```", source.split("\n### Tests", 1)[0], flags=re.S))
        pending, found = None, []
        for line in (x.strip() for x in text_of(source).split("\n")):
            if not line or line.startswith("#"):
                continue
            m = re.fullmatch(r"(8\d{1,5})(?: :)?(?: (.+?))?\.?", line)
            if m and m.group(2):
                found.append([m.group(1), m.group(2)])
                pending = None
                continue
            if m:
                pending = m.group(1)
                continue
            if pending:
                found.append([pending, line.rstrip(".")])
                pending = None
                continue
            for n, label in re.findall(r"(?<![\d,])(8\d{1,5}) « ([^»]+) »", line):
                found.append([n, label])
        for n, label in found:
            known = dict(accounts)
            if n in known:
                if known[n] != label:
                    sys.exit(f"pcg_comptes: account {n} named twice: {known[n]!r} and {label!r}")
                continue
            if not re.search(r"(?<!\d)" + n + r"(?!\d)", code):
                sys.exit(f"pcg_comptes: account {n} of {rel(path)} not in the code of its module")
            accounts.append([n, label])
    if not accounts:
        sys.exit("pcg_comptes: no account of class 8 read")
    return name, accounts


def catala_list(numbers):
    if not numbers:
        return "[]"
    rows = ["; ".join(numbers[i:i + PER_LINE]) for i in range(0, len(numbers), PER_LINE)]
    return "[\n    " + ";\n    ".join(rows) + "\n  ]"


def catala_block(accounts, italics):
    numbers = [a[0] for a in accounts]
    return (
        f"{BEGIN} (écrits par law-tools/sync/pcg_comptes.py à partir du\n# texte ci-dessus : ne pas modifier à la main), dans l'ordre du texte.\n"
        "champ d'application PlanDeComptes:\n"
        "  définition comptes sous condition texte sous forme Consolidation2026\n"
        f"  conséquence égal à {catala_list(numbers)}\n\n"
        "  # Les comptes imprimés en italiques dans le PDF de l'ANC (lus par\n"
        "  # law-tools/sync/anc_styles.sh) : d'utilisation facultative.\n"
        "  définition comptes_en_italiques sous condition texte sous forme Consolidation2026\n"
        f"  conséquence égal à {catala_list([n for n in numbers if n in italics])}\n"
        "```\n"
    )


def italics_2026(text, accounts):
    """The accounts printed in italics; a range ("471 à 473") takes the
    style of its first number, the only one the PDF prints."""
    in_range = set()
    for m in re.finditer(r"(\d{2,}) à (\d{2,})", text):
        in_range.update(str(n) for n in range(int(m.group(1)) + 1, int(m.group(2)) + 1))
    printed = [a[0] for a in accounts if a[0] not in in_range]
    st = styles(printed, *STYLES_2026)
    out, last = set(), None
    for n, _ in accounts:
        if n in st:
            last = st[n]
        if last == "I":
            out.add(n)
    return out


def ts_module(classes, accounts, italics, accounts_2019, special):
    q = lambda s: "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"
    cls = "\n".join(f"  [{c}, {q(label)}]," for c, label in sorted(classes.items()))
    rows = "\n".join(f"  [{q(n)}, {q(label)}]," for n, label in accounts)
    opt = "\n".join("  " + ", ".join(q(n) for n in chunk) + "," for chunk in
                    (lambda xs: [xs[i:i + PER_LINE] for i in range(0, len(xs), PER_LINE)])([n for n, _ in accounts if n in italics]))
    names = {"B": "bold", "N": "normal", "I": "italic"}
    rows8 = "\n".join(f"  [{q(n)}, {q(label)}]," for n, label in special[1])
    rows19 = "\n".join(f"  {{ account: {q(n)}, label: {q(label)}, style: '{names[st]}', from2021: {'true' if new else 'false'} }},"
                        for n, label, st, new in accounts_2019)
    return f"""/**
 * The list of accounts of the PCG (règlement ANC n° 2014-03, article
 * 1121-1), ANC consolidation of 1 January 2026: each number with its label
 * as the text gives it, in the order of the text. Written by
 * `python3 -I law-tools/sync/pcg_comptes.py sync` from the article in Catala
 * (normes/.../article_1121_1.catala_fr), whose module Pcg_1121_1 holds the
 * same numbers: do not edit.
 */

/** The classes the list names (CLASSE n : ...). */
export const PCG_CLASSES: ReadonlyMap<number, string> = new Map<number, string>([
{cls}
])

/** Number and label of each account of the list. */
export const PCG_ACCOUNT_LIST: ReadonlyArray<readonly [string, string]> = [
{rows}
]

/**
 * The accounts of the list printed in italics, whose use is optional: the
 * minimal plan of accounts is the others (article 1121-1, first paragraph).
 */
export const PCG_OPTIONAL_ACCOUNTS: ReadonlySet<string> = new Set<string>([
{opt}
])

/**
 * Class 8, which the list does not hold: its name in the cadre comptable
 * (article 1111-1), and the accounts articles 1231-80, 1231-88 and 1231-89
 * name, each number with its label as the article gives it, in the order of
 * the texts (fiscal years opened from 1 January 2025). Modules Pcg_1111_1,
 * Pcg_1231_80, Pcg_1231_88 and Pcg_1231_89 hold the same numbers.
 */
export const PCG_CLASS_8_NAME: string = {q(special[0])}

/** Number and label of each account of class 8 the articles name. */
export const PCG_CLASS_8_ACCOUNTS: ReadonlyArray<readonly [string, string]> = [
{rows8}
]

/**
 * The list before règlement ANC n° 2022-06 (fiscal years opened from 1
 * January 2019 to 31 December 2024): PCG article 932-1, ANC consolidation
 * of 1 January 2019, with the three accounts règlement ANC n° 2020-05
 * (article 6) inserts (`from2021`). Style: bold, the système abrégé;
 * normal and bold, the système de base; italic, the accounts the système
 * développé adds. Module Pcg2019_932_1 holds the same numbers.
 */
export const PCG_2019_ACCOUNT_LIST: ReadonlyArray<{{ readonly account: string; readonly label: string; readonly style: 'bold' | 'normal' | 'italic'; readonly from2021: boolean }}> = [
{rows19}
]
"""


ACCOUNT_2019 = re.compile(r"(?:^|(?<=[\s)]))(\d{2,6})(?:\s?[-–]\s?|\s(?=Mali))(?!\d)")


def parse_2019(text):
    """[(number, label)] of article 932-1, in the order of the text."""
    flow = " ".join(text[text.index("Classe 1 :"):].split())
    # Headings between accounts: the classes and "61/62 - Autres charges
    # externes".
    flow = re.sub(r"Classe \d : [^0-9]*?(?=\d{2})|61/62 - Autres charges externes", " ", flow)
    marks = list(ACCOUNT_2019.finditer(flow))
    out = []
    for m, nxt in zip(marks, marks[1:] + [None], strict=True):
        label = flow[m.end():nxt.start() if nxt else len(flow)].strip()
        out.append((m.group(1), label))
    numbers = [n for n, _ in out]
    if len(set(numbers)) != len(numbers):
        sys.exit("pcg_comptes: an account number appears twice in article 932-1")
    return out


def catala_block_2019(accounts):
    after = [n for n, _, _, _ in accounts]
    before = [n for n, _, _, new in accounts if not new]
    it = lambda xs: [n for n in xs if dict((a[0], a[2]) for a in accounts)[n] == "I"]
    bold = [n for n, _, st, _ in accounts if st == "B"]
    return (
        f"{BEGIN} (écrits par law-tools/sync/pcg_comptes.py à partir du\n# texte ci-dessus et du règlement ANC n° 2020-05, article 6 : ne pas\n# modifier à la main), dans l'ordre du texte.\n"
        "champ d'application PlanDeComptes:\n"
        "  définition comptes sous condition texte sous forme Consolidation2019\n"
        f"  conséquence égal à {catala_list(before)}\n"
        "  définition comptes sous condition texte sous forme Règlement2020_05\n"
        f"  conséquence égal à {catala_list(after)}\n\n"
        "  # Imprimés en gras (système abrégé) et en italiques (système développé)\n"
        "  # dans le PDF de l'ANC, lus par law-tools/sync/anc_styles.sh.\n"
        "  définition comptes_en_gras égal à\n"
        f"  {catala_list(bold)}\n"
        "  définition comptes_en_italiques égal à\n"
        f"  {catala_list(it(after))}\n"
        "```\n"
    )


def with_block(source, block):
    start = source.find(BEGIN)
    if start >= 0:
        end = source.index("```\n", source.index("\n", start + len(BEGIN))) + 4
        return source[:start] + block + source[end:]
    tests = source.index("\n### Tests")
    return source[:tests].rstrip("\n") + "\n\n" + block + source[tests:]


def wanted_2019():
    source = open(ARTICLE_2019).read()
    accounts = parse_2019(text_of(source))
    st = styles([n for n, _ in accounts], *STYLES_2019)
    rows = [(n, label, st[n], False) for n, label in accounts]
    amending = " ".join(open(REGLEMENT_2020_05, encoding="utf-8").read().split())
    for n, label, after in INSERTED_2020_05:
        if not re.search(re.escape(n) + r" - " + re.escape(label.split(" –")[0]), amending):
            sys.exit(f"pcg_comptes: account {n} not in règlement ANC n° 2020-05, article 6")
        i = next(i for i, r in enumerate(rows) if r[0] == after)
        rows.insert(i + 1, (n, label, "I", True))
    return with_block(source, catala_block_2019(rows)), rows


def wanted():
    source = open(ARTICLE).read()
    text = text_of(source)
    classes, accounts = parse(text)
    italics = italics_2026(text, accounts)
    article = with_block(source, catala_block(accounts, italics))
    article_2019, rows_2019 = wanted_2019()
    return article, article_2019, ts_module(classes, accounts, italics, rows_2019, class_8()), len(accounts)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("cmd", choices=["sync", "check"])
    cmd = a.parse_args().cmd
    article, article_2019, ts, n = wanted()
    stale = [(p, c) for p, c in [(ARTICLE, article), (ARTICLE_2019, article_2019), (TS, ts)] if differs(p, c)]
    if cmd == "sync":
        for p, c in stale:
            open(p, "w").write(c)
        print(f"pcg_comptes: {n} accounts, {len(stale)} files written")
        return
    for p, _ in stale:
        print("error:", rel(p), "is not what pcg_comptes.py sync writes from the text of article 1121-1")
    print(f"pcg_comptes: {n} accounts read from article 1121-1")
    sys.exit(1 if stale else 0)


if __name__ == "__main__":
    main()
