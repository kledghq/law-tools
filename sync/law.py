#!/usr/bin/env python3
"""Tools for the law tree, all reading the LEGI database of the DILA.

  law.py sync [--code CODE...]      write every article in force of every code
                                    as Markdown and the folder READMEs
  law.py implement CODE NUM [--from DAY] [--annexe ANNEXE]
                                    turn an article into Catala, in its own
                                    file: article_<n>.md becomes
                                    article_<n>.catala_fr, a module with
                                    every version in force from DAY
                                    and a version picker, ready for code
  law.py where CODE NUM             print the place of an article
  law.py links                      write modules/ (no database needed)
  law.py check [--structure-only]   check the tree (see below)

The tree follows the law. codes/<code>/ mirrors the plan of each code as
LEGI gives it (partie, livre, titre, chapitre, section...), one folder per
heading, with a README.md giving its title and contents. Each article in
force is one file at its place: article_<n>.md holds the text of its
versions in force today or later, written by sync, never by hand. Once
written in Catala, the article is article_<n>.catala_fr at the same place
instead: it starts with "> Module Cgi_287" (module names are global, hence
the code) and holds its declarations, a TexteApplicable scope picking the
version in force on a day, the text of each version with its code under
it, and its tests. Sync never touches it. An article that uses another
says "> Usage de Cgi_1657".

Catala wants a module's file named after the module: modules/ holds one
link per article in Catala, cgi_287.catala_fr -> its article_287.catala_fr.
The folder is derived and not in git: sync, implement and links write it,
and scripts/catala.sh of the law runs links before the compiler reads it.

check, structure (no database needed):
- every article in Catala starts with "> Module <Code>_<number>", module
  names are unique, every "> Usage de" names one;
- no "> Inclusion:" (articles share code as modules).

check, law text (needs LEGI):
- the .md files and READMEs are what sync writes;
- every article in Catala sits at the place LEGI gives its latest version;
- every "### Version du A au B | LEGIARTI..." or "### Version à compter du A
  | LEGIARTI..." heading (JORFARTI... for a text only in the Journal
  officiel) names an existing version with these dates (LEGI's
  end date is exclusive; 2999-01-01 means no end);
- every paragraph quoted under it appears word for word in that version
  (code blocks, Markdown tables, "[...]" and notes in parentheses skipped);
- no later version of the article exists that the file does not hold.

Run with python3 -I. LEGI database: ~/legal-data/legi/legi.sqlite or LEGI_DB.
"""

import argparse
import datetime
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib.files import files_under, module_of, out_of_sync, remove_empty_dirs, write_changed  # noqa: E402
from lib.paths import LEGI_DB, ROOT, rel  # noqa: E402
from lib.summary import PLACEHOLDER, placeholder_errors  # noqa: E402
from lib.text import ascii_slug, fill, natural, norm  # noqa: E402

CODES = os.path.join(ROOT, "codes")
OPEN_END = "2999-01-01"

# LEGI code alias -> (folder, name). These keep the folders and names given
# first; every other code of the LEGI index (its table code) gets a folder
# named from its title (load_codes).
CODE_NAMES = {
    "CGI": ("code_general_des_impots", "Code général des impôts"),
    "CGIAN1": ("code_general_des_impots_annexe_1", "Code général des impôts, annexe I"),
    "CGIAN2": ("code_general_des_impots_annexe_2", "Code général des impôts, annexe II"),
    "CGIAN3": ("code_general_des_impots_annexe_3", "Code général des impôts, annexe III"),
    "CGIAN4": ("code_general_des_impots_annexe_4", "Code général des impôts, annexe IV"),
    "LPF": ("livre_des_procedures_fiscales", "Livre des procédures fiscales"),
    "CCOM": ("code_de_commerce", "Code de commerce"),
    "CIBS": ("code_des_impositions_sur_les_biens_et_services", "Code des impositions sur les biens et services"),
}
FOLDER_CODES = {folder: code for code, (folder, _) in CODE_NAMES.items()}

HEADING = re.compile(
    r"^###\s+Version\s+(?:du\s+(\d{4}-\d{2}-\d{2})\s+au\s+(\d{4}-\d{2}-\d{2})|à\s+compter\s+du\s+(\d{4}-\d{2}-\d{2}))\s*\|\s*((?:LEGI|JORF)ARTI\d{12})\s*$"
)

# ---------------------------------------------------------------- names

KINDS = ["sous-paragraphe", "sous-section", "paragraphe", "section", "chapitre", "titre", "partie", "livre", "annexe"]
ORDINALS = {
    "premier": 1, "première": 1, "premiere": 1, "ier": 1, "1er": 1, "unique": 1,
    "deuxième": 2, "second": 2, "seconde": 2, "troisième": 3, "quatrième": 4,
    "cinquième": 5, "sixième": 6, "septième": 7, "huitième": 8, "neuvième": 9, "dixième": 10,
}
SUFFIXES = {"bis", "ter", "quater", "quinquies", "sexies", "septies", "octies", "nonies", "decies", "a", "b", "c", "d", "e", "f", "g", "h"}
ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def roman(tok):
    if not re.fullmatch(r"[ivxlc]+", tok):
        return None
    total, prev = 0, 0
    for ch in reversed(tok):
        v = ROMAN[ch]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    return total


def number(tok):
    tok = tok.lower().strip(".°")
    if tok in ORDINALS:
        return str(ORDINALS[tok])
    if tok.isdigit():
        return tok
    r = roman(tok)
    return str(r) if r else ascii_slug(tok)


def folder_name(segment):
    """'Section VII : Obligations des redevables' -> 'section_7';
    'I : Obligations générales' -> 'i'; 'Première Partie : ...' -> 'partie_1'."""
    label = segment.split(" : ", 1)[0].strip() if " : " in segment else segment.strip()
    words = label.replace(" ", " ").split()
    low = [w.lower() for w in words]
    for i, w in enumerate(low[:2]):
        if w in KINDS and (i == 0 or low[0] in ORDINALS):
            kind = w.replace("-", "_")
            if i == 1:  # "Première Partie"
                return f"{kind}_{ORDINALS[low[0]]}"
            rest = low[1:]
            if not rest or not (rest[0] in ORDINALS or re.fullmatch(r"[0-9]+[a-z]*|[ivxlc]+|[a-z]", rest[0].strip(".°"))):
                return short_slug(label)  # "PARTIE LÉGISLATIVE"
            parts = [number(rest[0])] + [ascii_slug(t) for t in rest[1:3] if t in SUFFIXES]
            return kind + "_" + "_".join(parts)
    # No kind: "I", "B", "C bis", "8-0 quinquies", "3° Prescriptions", "3. Actifs"
    if re.fullmatch(r"[0-9]+(-[0-9]+)?[°.]?|[IVXLC]+|[A-Za-z]", words[0]) and (len(words) == 1 or " : " in segment or words[0][-1] in "°." or low[1] in SUFFIXES or words[1][:1].isupper()):
        return "_".join([ascii_slug(low[0])] + [t for t in low[1:3] if t in SUFFIXES])
    return short_slug(label)


def short_slug(label):
    return "_".join(ascii_slug(label).split("_")[:6])


def article_file(num, ext=".md", code=None):
    """article_287.md (text only) or article_287.catala_fr (in Catala)."""
    return f"article_{ascii_slug(num)}{ext}"


def module_name(code, num):
    """Cgi_287: module names are global in Catala, hence the code."""
    return f"{ascii_slug(code)}_{ascii_slug(num)}".capitalize()


def segments(path):
    """The headings above an article (LEGI paths hold stray line breaks)."""
    return [re.sub(r"\s+", " ", x).strip() for x in path.split(" > ") if x.strip()]


def annexe_of(path):
    """The innermost annexe above an article, as its folders from the top of
    the code ("partie_arretes/livre_1/annexe_1_1_annexe_aux_articles"), or ""
    outside the annexes. Annexes number their own articles: in the Code de
    commerce, annexes II to X of annexe 1-1 and of annexe 7-10 are different
    texts with the same number. An article is its code, its number and its
    annexe."""
    names = [folder_name(x) for x in segments(path)]
    for i in range(len(names) - 1, -1, -1):
        if names[i].startswith("annexe"):
            return "/".join(names[: i + 1])
    return ""


def place(code, path, num, ext=".md"):
    """Folder and file of an article, from its LEGI path."""
    folders = [CODE_NAMES[code][0]] + [folder_name(x) for x in segments(path)]
    return os.path.join(CODES, *folders), article_file(num, ext, code)


# ---------------------------------------------------------------- helpers

_catala = None


def catala_articles(normes=False):
    """Articles in Catala: every .catala_fr file of codes/ (checked against
    LEGI here), and with normes=True those of normes/, formulaires/,
    accords/ and eu/ too (the ANC regulations, the tax forms, the texts of
    social law outside the codes and the texts of the European Union, checked
    against their texts by law-tools/sync/normes.py, law-tools/sync/formulaires.py,
    law-tools/sync/accords.py and law-tools/sync/eu.py)."""
    global _catala
    if _catala is None:
        out = {"codes": [], "normes": [], "formulaires": [], "accords": [], "eu": []}
        for top in out:
            out[top] = files_under(os.path.join(ROOT, top), ".catala_fr")
        _catala = out
    return _catala["codes"] + (_catala["normes"] + _catala["formulaires"] + _catala["accords"] + _catala["eu"] if normes else [])


MODULES = os.path.join(ROOT, "modules")


def module_links():
    """What modules/ must hold: {cgi_287.catala_fr: relative target}."""
    want = {}
    for f, name in modules().items():
        if name:
            want[name.lower() + ".catala_fr"] = os.path.relpath(f, MODULES)
    return want


def db_open(path):
    if not os.path.exists(path):
        sys.exit(f"LEGI database not found at {path} (use --legi or LEGI_DB)")
    db = sqlite3.connect(path)
    load_codes(db)
    return db


def load_codes(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='code'").fetchone():
        return
    folders = {f for f, _ in CODE_NAMES.values()}
    for alias, title in db.execute("SELECT alias, title FROM code ORDER BY alias"):
        if alias in CODE_NAMES:
            continue
        folder = ascii_slug(title)
        m = re.match(r"(LOI|LOI_ORGANIQUE|ORDONNANCE|DECRET|ARRETE|AVIS)_", alias)
        if m:
            # An uncodified text (scripts in law-tools/sources/legi/textes.py):
            # codes/textes_non_codifies/<nature>/<alias>, titled without the
            # JORF footnote mark.
            title = re.sub(r"\s*\(\d+\)\s*$", "", title).strip()
            nature = {"LOI": "lois", "LOI_ORGANIQUE": "lois", "ORDONNANCE": "ordonnances",
                      "DECRET": "decrets", "ARRETE": "arretes", "AVIS": "avis"}[m.group(1)]
            folder = f"textes_non_codifies/{nature}/{alias.lower()}"
        if folder in folders:
            sys.exit(f"code {alias}: folder {folder} already used; name it in CODE_NAMES")
        folders.add(folder)
        CODE_NAMES[alias] = (folder, title)


def latest(db, code, num, since="0000-00-00"):
    return db.execute(
        "SELECT id, debut, fin, path, body FROM art WHERE code=? AND num=? AND fin>? ORDER BY debut, id",
        (code, num, since),
    ).fetchall()


# ---------------------------------------------------------------- articles

def article_content(code, num, rows):
    """The Markdown of an article: heading, place in the code, one section
    per version (rows: id, debut, fin, path, body, oldest first)."""
    lines = [f"## {CODE_NAMES[code][1]}, article {num}", "", "_" + " ; ".join(segments(rows[-1][3])) + "_"]
    for art_id, debut, fin, _, body in rows:
        dates = f"à compter du {debut}" if fin == OPEN_END else f"du {debut} au {fin}"
        lines += ["", f"### Version {dates} | {art_id}", ""]
        lines.append(fill(body))
    return "\n".join(lines) + "\n"


def in_force(db, code, num, today):
    """Versions in force on today or later; exits when the article is not."""
    rows = latest(db, code, num, today)
    if not rows:
        last = db.execute("SELECT MAX(fin) FROM art WHERE code=? AND num=?", (code, num)).fetchone()[0]
        sys.exit(f"{code} {num} is not in LEGI" if last is None else f"{code} {num} is not in force (last version ended {last})")
    return rows


def one_article(code, num, rows, annexe=None):
    """The rows of one article: the number may be used by several annexes
    (annexe_of), then annexe names the one meant."""
    groups = {}
    for r in rows:
        groups.setdefault(annexe_of(r[3]), []).append(r)
    if annexe is not None:
        if annexe not in groups:
            sys.exit(f"{code} {num} is not in annexe {annexe} (it is in: {', '.join(sorted(groups)) or 'none'})")
        return groups[annexe]
    if len(groups) > 1:
        sys.exit(f"{code} {num} is in several annexes ({', '.join(sorted(groups))}): name one with --annexe")
    return rows


def cmd_where(args):
    db = db_open(args.legi)
    code, num = args.code.upper(), " ".join(args.num)
    rows = one_article(code, num, in_force(db, code, num, args.date or datetime.date.today().isoformat()), args.annexe)
    d, f = place(code, rows[-1][3], num)
    impl = os.path.join(d, article_file(num, ".catala_fr"))
    print(rel(impl if os.path.exists(impl) else os.path.join(d, f)))


def cmd_implement(args):
    db = db_open(args.legi)
    code, num = args.code.upper(), " ".join(args.num)
    annexe = annexe_of(one_article(code, num, in_force(db, code, num, args.date or datetime.date.today().isoformat()), args.annexe)[-1][3])
    rows = one_article(code, num, latest(db, code, num, args.since), annexe)
    d, f = place(code, rows[-1][3], num)
    out = os.path.join(d, article_file(num, ".catala_fr"))
    if os.path.exists(out) and not args.force:
        sys.exit(f"{rel(out)} exists (--force to rewrite it from LEGI, losing its code)")
    os.makedirs(d, exist_ok=True)
    open(out, "w").write(module_skeleton(code, num, rows))
    md = os.path.join(d, f)
    if os.path.exists(md):
        os.remove(md)
    write_links()
    print(rel(out))
    print("Next: declare the scope, write the code under each version and the tests; scripts/run.sh of the law runs them; then law.py sync.")


def module_skeleton(code, num, rows):
    """An article module that compiles: declarations, version picker, the
    text of each version, an empty Tests section."""
    name = module_name(code, num)

    def tag(debut):
        return f"{ascii_slug(code).capitalize().replace('_', '')}{ascii_slug(num).replace('_', '')}_{debut.replace('-', '_')}"

    head, versions = article_content(code, num, rows).split("\n### Version", 1)
    # A version that never applied (it ends on or before its start, "mort-né")
    # keeps its text below but gets no constructor; of versions starting the
    # same day, the one that lasts applies.
    live = {}
    for r in rows:
        if r[2] > r[1] and (r[1] not in live or r[2] > live[r[1]][2]):
            live[r[1]] = r
    live = [live[k] for k in sorted(live)]
    ctors = "\n".join(f"  -- {tag(r[1])}" for r in live)
    picker = ["champ d'application TexteApplicable:", "  étiquette avant_premiere_version", "  définition texte égal à AucunTexte"]
    previous = "avant_premiere_version"
    for i, r in enumerate(live):
        label = f"version_{i + 1}"
        picker += ["", f"  étiquette {label}", f"  exception {previous}",
                   f"  définition texte sous condition date_appréciation >= |{r[1]}|", f"  conséquence égal à {tag(r[1])}"]
        previous = label
    if live[-1][2] != OPEN_END:
        picker += ["", f"  exception {previous}", f"  définition texte sous condition date_appréciation >= |{live[-1][2]}|",
                   "  conséquence égal à AucunTexte"]
    first = rows[0][1]
    return f"""> Module {name}

{head.rstrip()}

{PLACEHOLDER} Versions tenues : une section par
version ci-dessous. Avant le {first}, pas de règle : TexteApplicable donne
AucunTexte.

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

### Version{versions.rstrip()}

### Tests

```catala
#[test]
déclaration champ d'application TestAvant:
  résultat texte contenu Texte

champ d'application TestAvant:
  définition texte égal à
    (résultat de TexteApplicable avec
      {{ -- date_appréciation: |{(datetime.date.fromisoformat(first) - datetime.timedelta(days=1)).isoformat()}| }}).texte
  assertion texte sous forme AucunTexte
```
"""


# ---------------------------------------------------------------- sync

def implemented(db):
    """{(code, num, annexe): article file in Catala} from the LEGIARTI ids of each file."""
    out = {}
    for f in catala_articles():
        ids = re.findall(r"^###\s.*\|\s*((?:LEGI|JORF)ARTI\d{12})\s*$", open(f).read(), re.M)
        for i in ids:
            row = db.execute("SELECT code, num, path FROM art WHERE id=?", (i,)).fetchone()
            if row:
                out[(row[0], row[1], annexe_of(row[2]))] = f
                break
    return out


def rule_of():
    """{article in Catala: its module name}."""
    return modules()


def plan(db, today, codes):
    """Every file sync writes: {path: content}."""
    impl = implemented(db)
    rules = rule_of()
    out = {}
    folders = {}  # folder path -> {"titles": set, "dirs": set, "articles": [(key, num, file)]}

    def folder(p):
        return folders.setdefault(p, {"titles": set(), "dirs": set(), "articles": []})

    stats = {}
    for code in codes:
        rows = db.execute(
            "SELECT num, id, debut, fin, path, body FROM art WHERE code=? AND fin>? ORDER BY num, debut, id",
            (code, today),
        ).fetchall()
        by_num = {}
        for num, *r in rows:
            by_num.setdefault((num, annexe_of(r[3])), []).append(tuple(r))
        root = os.path.join(CODES, CODE_NAMES[code][0])
        folder(root)["titles"].add(CODE_NAMES[code][1])
        n_impl = 0
        for (num, annexe), rs in by_num.items():
            path = rs[-1][3]
            if (code, num, annexe) in impl:
                f = impl[(code, num, annexe)]
                n_impl += 1
            else:
                d, name = place(code, path, num, ".md")
                f = os.path.join(d, name)
                out[f] = article_content(code, num, rs)
            # folders on the way
            parent = root
            for seg, name in zip(segments(path), [folder_name(x) for x in segments(path)], strict=True):
                child = os.path.join(parent, name)
                folder(parent)["dirs"].add(child)
                folder(child)["titles"].add(seg)
                parent = child
            folder(os.path.dirname(f))["articles"].append((natural(num), num, f))
        stats[code] = (len(by_num), n_impl)

    # counts and order of each folder: by its smallest article number
    counts, first = {}, {}

    def walk(p):
        if p in counts:
            return counts[p]
        fo = folders[p]
        total = len(fo["articles"])
        done = sum(1 for _, _, f in fo["articles"] if f in rules)
        keys = [k for k, _, _ in fo["articles"]]
        for c in fo["dirs"]:
            t, d = walk(c)
            total, done = total + t, done + d
            keys.append(first[c])
        first[p] = min(keys) if keys else [10**9]
        counts[p] = (total, done)
        return counts[p]

    for p in list(folders):
        walk(p)

    def title(p):
        return " / ".join(sorted(folders[p]["titles"]))

    def count(p):
        t, d = counts[p]
        return f"{t} article{'s' if t > 1 else ''}" + (f", {d} in Catala" if d else "")

    for p, fo in folders.items():
        crumbs, q = [], os.path.dirname(p)
        while q.startswith(CODES + os.sep) and q in folders:
            crumbs.insert(0, f"[{title(q)}]({os.path.relpath(os.path.join(q, 'README.md'), p)})")
            q = os.path.dirname(q)
        lines = [f"# {title(p)}", ""]
        if crumbs:
            lines += [" › ".join(crumbs), ""]
        lines += [count(p) + ". Written by `python3 -I law-tools/sync/law.py sync` from LEGI: do not edit."]
        if fo["dirs"]:
            lines += ["", "## Subdivisions", ""]
            for c in sorted(fo["dirs"], key=lambda c: (first[c], c)):
                lines.append(f"- [{title(c)}]({os.path.basename(c)}/README.md): {count(c)}")
        if fo["articles"]:
            lines += ["", "## Articles", ""]
            for _, num, f in sorted(fo["articles"]):
                if f in rules:
                    lines.append(f"- [Article {num}]({os.path.basename(f)}): in Catala, module {rules.get(f, '?')}")
                else:
                    lines.append(f"- [Article {num}]({os.path.basename(f)})")
        out[os.path.join(p, "README.md")] = "\n".join(lines) + "\n"

    # codes/README.md
    lines = ["# Codes", "", f"Articles in force on {today} or later. Written by `python3 -I law-tools/sync/law.py sync`: do not edit.", ""]
    def pct(d, n):
        if not d or not n:
            return "0 %"
        x = 100 * d / n
        return f"{x:.2f} %" if x >= 0.1 else f"{x:.2g} %"

    code_rows, total_n, total_d = [], 0, 0
    for code in codes:
        root = os.path.join(CODES, CODE_NAMES[code][0])
        n, d = stats[code]
        total_n, total_d = total_n + n, total_d + d
        lines.append(f"- [{CODE_NAMES[code][1]}]({CODE_NAMES[code][0]}/README.md): {count(root)}")
        code_rows.append(f"| [{CODE_NAMES[code][1]}](codes/{CODE_NAMES[code][0]}/README.md) | {n} | {d} | {pct(d, n)} |")
    out[os.path.join(CODES, "README.md")] = "\n".join(lines) + "\n"
    return out


def generated_files():
    """Files sync owns: every .md under codes/."""
    return set(files_under(CODES, ".md"))


def write_links():
    """modules/: one link per article in Catala, named after its module."""
    global _catala
    _catala = None
    want = module_links()
    os.makedirs(MODULES, exist_ok=True)
    for f in os.listdir(MODULES):
        p = os.path.join(MODULES, f)
        if f not in want or not os.path.islink(p) or os.readlink(p) != want[f]:
            os.remove(p)
    for f, target in want.items():
        if not os.path.lexists(os.path.join(MODULES, f)):
            os.symlink(target, os.path.join(MODULES, f))


def sync_codes(db, args):
    if getattr(args, "code", None):
        return [c.upper() for c in args.code]
    held = [c for c in CODE_NAMES if db.execute("SELECT 1 FROM art WHERE code=? LIMIT 1", (c,)).fetchone()]
    return sorted(held, key=lambda c: ascii_slug(CODE_NAMES[c][1]))


def cmd_sync(args):
    db = db_open(args.legi)
    today = args.date or datetime.date.today().isoformat()
    want = plan(db, today, sync_codes(db, args))
    written = write_changed(want)
    removed = 0
    for p in generated_files() - set(want):
        os.remove(p)
        removed += 1
    write_links()
    remove_empty_dirs(CODES)
    n = sum(1 for p in want if os.path.basename(p) != "README.md" and p.endswith(".md")) - 1
    print(f"{n} articles in Markdown, {len(implemented(db))} in Catala; {written} files written, {removed} removed")


# ---------------------------------------------------------------- check

def modules():
    """{article file: module name} for every article in Catala: codes, ANC regulations, tax forms, accords, EU texts."""
    return {f: module_of(f) for f in catala_articles(normes=True)}


def check_structure(errors):
    """Every article in Catala starts with "> Module <Code>_<number>",
    module names are unique, "> Usage de" names a module, no inclusion."""
    mods = modules()
    names = {}
    for f, name in mods.items():
        num = os.path.basename(f)[len("article_"): -len(".catala_fr")]
        if not os.path.basename(f).startswith("article_"):
            errors.append(f"{rel(f)}: an article in Catala is article_<number>.catala_fr")
        m = re.match(r"^> Module (\S+)$", open(f).readline().strip())
        if not m:
            errors.append(f"{rel(f)}: the first line must be > Module <Code>_{num}")
            continue
        name = m.group(1)
        if not name.lower().endswith("_" + num) or len(name) == len(num) + 1:
            errors.append(f"{rel(f)}: module {name} must be <Code>_{num}")
        if name in names:
            errors.append(f"{rel(f)}: module {name} already defined in {rel(names[name])}")
        names[name] = f
    for f in mods:
        text = open(f).read()
        if re.search(r"^> Inclusion:", text, re.M):
            errors.append(f"{rel(f)}: no > Inclusion: an article uses another with > Usage de")
        for used in re.findall(r"^> Usage de (\S+)", text, re.M):
            if used not in names:
                errors.append(f"{rel(f)}: uses {used}, which is no article module")
    return mods, None


def sections(path):
    """(heading match, quoted paragraphs) for each version heading of a file."""
    text = re.sub(r"```.*?```", "\n\n", open(path).read(), flags=re.S)
    out, cur, paras = [], None, []
    for block in re.split(r"\n\s*\n", text):
        lines = [l for l in block.strip().split("\n") if l.strip()]
        if not lines:
            continue
        if lines[0].startswith("#"):
            if cur:
                out.append((cur, paras))
            cur, paras = None, []
            m = HEADING.match(lines[0].strip())
            if lines[0].startswith("###") and re.search(r"(LEGI|JORF)ARTI", lines[0]) and not m:
                out.append((lines[0], None))
            cur = m
            lines = lines[1:]
            if not lines:
                continue
        if cur is None:
            continue
        p = " ".join(lines)
        if p.startswith("|") or p.startswith("(") or p.strip() == "[...]" or p.startswith(">"):
            continue
        paras.append(p)
    if cur:
        out.append((cur, paras))
    return out


def held_articles(db, errors):
    """{article file: (code, num, [version rows held])}, checking each version."""
    held = {}
    for f in catala_articles():
        versions = []
        for m, paras in sections(f):
            if paras is None:
                errors.append(f"{rel(f)}: malformed version heading: {m}")
                continue
            start, end, open_start, art_id = m.groups()
            start, end = start or open_start, end or OPEN_END
            row = db.execute("SELECT code, num, debut, fin, path, body FROM art WHERE id=?", (art_id,)).fetchone()
            if not row:
                errors.append(f"{rel(f)}: {art_id} not found in LEGI")
                continue
            code, num, debut, fin, path, body = row
            where = f"{rel(f)}: {art_id}"
            if (debut, fin) != (start, end):
                errors.append(f"{where}: LEGI says {debut} -> {fin}, the heading says {start} -> {end}")
            nbody = norm(body)
            for p in paras:
                if norm(p) not in nbody:
                    errors.append(f"{where}: not in the text of this version: {p[:90]}...")
            versions.append(row)
        if not versions:
            errors.append(f"{rel(f)}: no version heading")
            continue
        if len({(v[0], v[1], annexe_of(v[4])) for v in versions}) > 1:
            errors.append(f"{rel(f)}: versions of different articles in one file")
        code, num, annexe = versions[0][0], versions[0][1], annexe_of(versions[0][4])
        last = max(versions, key=lambda v: v[2])
        d, name = place(code, last[4], num, ".catala_fr")
        if os.path.join(d, name) != f:
            errors.append(f"{rel(f)}: {code} {num} belongs at {rel(os.path.join(d, name))}")
        # A version that ends before it starts (MODIFIE_MORT_NE, stillborn)
        # never applies: it is not asked for.
        for art_id, debut, path in db.execute("SELECT id, debut, path FROM art WHERE code=? AND num=? AND debut>? AND fin>debut ORDER BY debut", (code, num, last[2])):
            if annexe_of(path) == annexe:
                errors.append(f"{rel(f)}: version {art_id} from {debut} is not held (the law changed: add it to the rule)")
        held[f] = (code, num, versions)
    return held


def check_openfisca_use(errors):
    """OpenFisca is only compared with: no article module outside test/openfisca/
    uses an Openfisca_* module, and no TypeScript file of the package (src/,
    src/generated aside, which holds them) imports one: src/modules,
    src/index.ts, and src/api in the checkouts that still have it."""
    for f in catala_articles(normes=True):
        for i, line in enumerate(open(f), 1):
            if re.match(r"^>\s*Usage de Openfisca_", line):
                errors.append(f"{rel(f)}:{i}: uses an OpenFisca module (OpenFisca is for comparisons in test/openfisca/ only)")
    src = os.path.join(ROOT, "src")
    generated = os.path.join(src, "generated")
    openfisca = re.compile(r"""(?:from\s+|import\(\s*)['"](?:\.\.?/)+(?:[\w-]+/)*generated/Openfisca_""")
    for d, dirs, names in sorted(os.walk(src)):
        dirs[:] = sorted(x for x in dirs if os.path.join(d, x) != generated)
        for name in sorted(names):
            if not name.endswith(".ts"):
                continue
            path = os.path.join(d, name)
            for i, line in enumerate(open(path), 1):
                if openfisca.search(line):
                    errors.append(f"{rel(path)}:{i}: imports an OpenFisca module (OpenFisca is for comparisons in test/openfisca/ only)")


def cmd_check(args):
    errors = []
    mods, _ = check_structure(errors)
    check_openfisca_use(errors)
    errors += placeholder_errors(catala_articles())
    print(f"structure: {len(mods)} modules, {len(catala_articles(normes=True))} articles")
    if not args.structure_only:
        db = db_open(args.legi)
        held = held_articles(db, errors)
        print(f"law text: {sum(len(v[2]) for v in held.values())} versions of {len(held)} articles in Catala checked against LEGI")
        want = plan(db, args.date or datetime.date.today().isoformat(), sync_codes(db, args))
        stale = out_of_sync(want, generated_files())
        for p in stale[:20]:
            errors.append(f"{rel(p)}: not what sync writes (run law.py sync)")
        if len(stale) > 20:
            errors.append(f"... and {len(stale) - 20} more files out of sync")
        print(f"markdown: {len(want)} files compared with LEGI")
    for e in errors:
        print("error:", e)
    sys.exit(1 if errors else 0)


# ---------------------------------------------------------------- main

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--legi", default=LEGI_DB)
    a.add_argument("--date", help="day the law is read on (default: today)")
    sub = a.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("implement")
    i.add_argument("code")
    i.add_argument("num", nargs="+")
    i.add_argument("--from", dest="since", default="0000-00-00")
    i.add_argument("--force", action="store_true")
    i.add_argument("--annexe", help="the annexe of the article, when its number is used in several (folder name)")
    w = sub.add_parser("where")
    w.add_argument("code")
    w.add_argument("num", nargs="+")
    w.add_argument("--annexe", help="as for implement")
    c = sub.add_parser("check")
    c.add_argument("--structure-only", action="store_true")
    sub.add_parser("links")
    y = sub.add_parser("sync")
    y.add_argument("--code", nargs="*")
    args = a.parse_args()
    {"implement": cmd_implement, "where": cmd_where, "check": cmd_check, "sync": cmd_sync, "links": lambda _: write_links()}[args.cmd](args)


if __name__ == "__main__":
    main()
