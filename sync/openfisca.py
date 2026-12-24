#!/usr/bin/env python3
"""A bridge from OpenFisca to Catala: the parameters of openfisca-france
(rates, thresholds and scales, with their dates and references) written as
Catala modules in test/openfisca/, one module per OpenFisca folder.

  openfisca.py sync      write test/openfisca/ from the OpenFisca parameters
  openfisca.py check     check test/openfisca/ is what sync writes
  openfisca.py audit     compare each parameter with the article it cites, in
                         LEGI (~/legal-data/legi/legi.sqlite or LEGI_DB), and
                         write test/openfisca/AUDIT.md

The parameters come from openfisca-france, the submodule
vendor/openfisca-france (law-tools/sync/openfisca-checkout.sh checks out only
openfisca_france/parameters, which is all this reads; OPENFISCA_DIR for
another checkout), at the commit this repository pins, also written in
test/openfisca/README.md. Each parameter becomes a
scope named after it, with its values by date in a table and in Catala:

- a value (a rate, an amount): scope with input date_appréciation and
  result valeur, one definition per period; before the first date, or after
  OpenFisca ends the parameter (value null), there is no value and Catala
  stops with an error;
- a scale of marginal rates (barème): scope with inputs date_appréciation,
  assiette and, when thresholds are counted in ceilings of the social
  security (PSS), plafond_sécurité_sociale; result montant, the sum over the
  brackets of the rate times the part of the base in the bracket.

Only values in force from 2002-03-31 are written: before that date OpenFisca
keeps amounts in francs under the same unit. A parameter with another kind
of value (text, a list) is left out and counted.

The modules are data, not law: the law of an article stays in codes/, written
from LEGI. test/openfisca/openfisca_comparaisons.catala_fr (written by hand) checks articles
in Catala against these modules, so a difference between these rules and OpenFisca
fails the tests.
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib.files import out_of_sync, write_changed  # noqa: E402
from lib.paths import LEGI_DB, ROOT, rel  # noqa: E402
from lib.text import ascii_slug  # noqa: E402

OUT = os.path.join(ROOT, "test", "openfisca")
REPO = os.environ.get("OPENFISCA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vendor", "openfisca-france"))
PARAMS = os.path.join(REPO, "openfisca_france", "parameters")
# OpenFisca changes amounts from francs to euros on 2002-03-31 (it cites
# regulation (EC) 974/98, article 14): earlier amounts are in francs.
SINCE = "2002-03-31"
# Files of test/openfisca/ that sync leaves alone: written by hand, or by audit.
HAND_WRITTEN = {"openfisca_comparaisons.catala_fr", "AUDIT.md"}

# OpenFisca folder -> module. prelevements_sociaux: one module per subfolder.
GROUPS = [
    ("taxation_societes", "Openfisca_taxation_societes", "Taxation des sociétés"),
    ("prelevements_sociaux/*", "Openfisca_ps_{}", "Prélèvements sociaux : {}"),
]


def load_all(paths):
    """YAML files -> {path: data}, through Ruby's YAML (Psych, in Ruby's
    standard library): dates come back as ISO strings."""
    script = r'''
require "yaml"; require "json"; require "date"
out = {}
ARGV.each { |p| out[p] = YAML.safe_load(File.read(p), permitted_classes: [Date]) }
conv = ->(x) { x.is_a?(Hash) ? x.map { |k, v| [k.to_s, conv.(v)] }.to_h : x.is_a?(Array) ? x.map { |v| conv.(v) } : x.is_a?(Date) ? x.iso8601 : x }
print JSON.generate(conv.(out))
'''
    res = subprocess.run(["ruby", "-e", script, *paths], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def camel(s):
    s = ascii_slug(s)
    c = "".join(w[:1].upper() + w[1:] for w in s.split("_") if w)
    return c if c[:1].isalpha() else "P" + c


def lit_dec(v):
    s = repr(float(v))
    if "e" in s:
        s = f"{float(v):.12f}".rstrip("0")
    a, b = s.split(".")
    return f"{a},{b or '0'}"


def lit_money(v):
    cents = round(float(v) * 100)
    neg = cents < 0
    cents = abs(cents)
    e, c = divmod(cents, 100)
    s = f"{e:,}".replace(",", " ")
    return ("-" if neg else "") + s + (f",{c:02d}" if c else "") + " €"


def periods(values):
    """{date: {value: v}} -> [(start, end or None, v)] from SINCE, nulls ending."""
    items = sorted((d, (x or {}).get("value") if isinstance(x, dict) else x) for d, x in values.items())
    out = []
    for i, (d, v) in enumerate(items):
        end = items[i + 1][0] if i + 1 < len(items) else None
        if v is None or (end is not None and end <= SINCE):
            continue
        out.append((max(d, SINCE), end, v))
    return out


def condition(start, end):
    c = f"date_appréciation >= |{start}|"
    if end:
        c += f" et date_appréciation < |{end}|"
    return c


def link(href):
    """A reference's URL, without a text fragment (#:~:text=...)."""
    return href.split("#:~:")[0].replace(" ", "%20")


def references(meta):
    """Markdown lines for the references of a parameter, by date."""
    ref = (meta or {}).get("reference") or {}
    out = []
    if isinstance(ref, dict):
        # From the reference of the value in force on SINCE.
        cutoff = max([k for k in ref if k <= SINCE], default=SINCE)
        for d in sorted(ref):
            if d < cutoff:
                continue
            rs = ref[d] if isinstance(ref[d], list) else [ref[d]]
            for r in rs:
                if isinstance(r, dict):
                    t = r.get("title", "").strip()
                    out.append(f"- {d} : " + (f"[{t}]({link(r['href'])})" if r.get("href") else t))
                elif r:
                    out.append(f"- {d} : {r}")
    elif isinstance(ref, list):
        for r in ref:
            if isinstance(r, dict):
                t = r.get("title", "").strip()
                out.append("- " + (f"[{t}]({link(r['href'])})" if r.get("href") else t))
    return out


def value_param(name, scope, data):
    """A parameter with values: (metadata, code, prose) or None if not numeric."""
    meta = data.get("metadata") or {}
    unit = meta.get("unit", "")
    ps = periods(data.get("values") or {})
    if not ps:
        return None
    vals = [v for _, _, v in ps]
    if all(isinstance(v, bool) for v in vals):
        typ, lit = "booléen", lambda v: "vrai" if v else "faux"
    elif all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
        if unit == "currency":
            typ, lit = "argent", lit_money
        else:
            typ, lit = "décimal", lit_dec
    else:
        return None
    decl = [f"déclaration champ d'application {scope}:",
            f"  # {name}" + (f" (unité OpenFisca : {unit})" if unit else ""),
            "  entrée date_appréciation contenu date",
            f"  résultat valeur contenu {typ}"]
    code = [f"champ d'application {scope}:"]
    for s, e, v in ps:
        code += [f"  définition valeur sous condition {condition(s, e)}", f"  conséquence égal à {lit(v)}"]
    table = ["| Du | Au | Valeur |", "|---|---|---|"] + [f"| {s} | {e or ''} | {lit(v)} |" for s, e, v in ps]
    return decl, code, table


def scale_param(name, scope, data):
    """A scale of marginal rates (brackets of threshold and rate)."""
    meta = data.get("metadata") or {}
    brackets = data.get("brackets") or []
    if not brackets or any("rate" not in b or "threshold" not in b for b in brackets):
        return None
    tunit = meta.get("threshold_unit", "currency")
    if tunit not in ("PSS", "currency"):
        return None
    dates = sorted({d for b in brackets for k in ("threshold", "rate") for d in b[k]})

    def at(series, d):
        ks = [k for k in series if k <= d]
        if not ks:
            return None
        x = series[max(ks)]
        return x.get("value") if isinstance(x, dict) else x

    pieces = []
    for i, d in enumerate(dates):
        end = dates[i + 1] if i + 1 < len(dates) else None
        if end is not None and end <= SINCE:
            continue
        bs = sorted((at(b["threshold"], d), at(b["rate"], d)) for b in brackets
                    if at(b["threshold"], d) is not None and at(b["rate"], d) is not None)
        if not bs:
            continue
        if pieces and pieces[-1][2] == bs:
            pieces[-1] = (pieces[-1][0], end, bs)
        else:
            pieces.append((max(d, SINCE), end, bs))
    if not pieces:
        return None
    pss = tunit == "PSS"
    decl = [f"déclaration champ d'application {scope}:",
            f"  # {name} : barème à taux marginaux"
            + (", seuils en plafonds de la sécurité sociale" if pss else ""),
            "  entrée date_appréciation contenu date",
            "  entrée assiette contenu argent"]
    if pss:
        decl.append("  entrée plafond_sécurité_sociale contenu argent")
    decl.append("  résultat montant contenu argent")

    def seuil(t):
        return f"plafond_sécurité_sociale * {lit_dec(t)}" if pss else lit_money(t)

    code = [f"champ d'application {scope}:"]
    table = ["| Du | Au | Seuil" + (" (en PSS)" if pss else "") + " | Taux |", "|---|---|---|---|"]
    for s, e, bs in pieces:
        terms = []
        for t, r in bs:
            table.append(f"| {s} | {e or ''} | {lit_dec(t) if pss else lit_money(t)} | {lit_dec(r)} |")
        # Adjacent brackets with the same rate are one bracket: OpenFisca splits
        # some at a ceiling that changes nothing (APEC: 0,036 % from 0 to 1 and
        # from 1 to 4 ceilings), and rounding each part to the cent would lose a
        # cent that the single contribution line does not.
        merged = [b for k, b in enumerate(bs) if k == 0 or bs[k - 1][1] != b[1]]
        bs = merged
        for k, (t, r) in enumerate(bs):
            lo = seuil(t)
            if k + 1 < len(bs):
                hi = seuil(bs[k + 1][0])
                part = (f"(si assiette <= {lo} alors 0 €\n       sinon si assiette >= {hi} alors {hi} - ({lo})\n"
                        f"       sinon assiette - ({lo}))")
            else:
                part = f"(si assiette <= {lo} alors 0 € sinon assiette - ({lo}))"
            terms.append(f"{part} * {lit_dec(r)}")
        code += [f"  définition montant sous condition {condition(s, e)}", "  conséquence égal à",
                 "    " + "\n    + ".join(terms)]
    return decl, code, table


def params(folder, data_of):
    """[(name, file, data)] of a folder, walking nested parameters."""
    out = []

    def walk(name, data, path):
        if not isinstance(data, dict):
            return
        if "values" in data or "brackets" in data:
            out.append((name, path, data))
            return
        for k, v in data.items():
            if k not in ("description", "metadata", "documentation"):
                walk(f"{name}.{k}", v, path)

    for p in sorted(data_of):
        rel = os.path.relpath(p, PARAMS)
        if not rel.startswith(folder + "/") or os.path.basename(p) == "index.yaml":
            continue
        walk(rel[:-5].replace("/", "."), data_of[p], rel)
    return out


def module(name, title, folder, data_of, commit):
    lines = [f"> Module {name}", "", f"## OpenFisca : {title}", "",
             f"Paramètres d'openfisca-france, dossier `{folder}`, commit {commit[:10]}, "
             f"écrits par `python3 -I law-tools/sync/openfisca.py sync` : ne pas modifier.",
             f"Valeurs en vigueur à compter du {SINCE}. Ce sont des données d'OpenFisca, pas le texte",
             "de la loi : chaque paramètre cite ses sources."]
    skipped, scopes = [], set()
    n = 0
    for pname, path, data in params(folder, data_of):
        rel = pname[len(folder.replace("/", ".")) + 1:]
        scope = camel(rel)
        while scope in scopes:
            scope += "Bis"
        scopes.add(scope)
        r = (scale_param if "brackets" in data else value_param)(pname, scope, data)
        if r is None:
            skipped.append(pname)
            continue
        decl, code, table = r
        n += 1
        desc = (data.get("description") or "").strip()
        meta = data.get("metadata") or {}
        lines += ["", f"### {desc or rel} | {pname}", "",
                  f"Champ d'application `{scope}`, fichier `openfisca_france/parameters/{path}`."]
        if meta.get("last_value_still_valid_on"):
            lines.append(f"Dernière valeur vérifiée par OpenFisca le {meta['last_value_still_valid_on']}.")
        lines += [""] + table
        refs = references(meta)
        if refs:
            lines += ["", "Références :", ""] + refs
        lines += ["", "```catala-metadata"] + decl + ["```", "", "```catala"] + code + ["```"]
    if skipped:
        lines += ["", "### Paramètres non repris", "",
                  "Sans valeur numérique à compter de " + SINCE + ", ou barème d'un autre type :", ""]
        lines += [f"- {s}" for s in skipped]
    return "\n".join(lines) + "\n", n, len(skipped)


def sources():
    """(folders [(folder, module, title)], {path: data}, commit)."""
    if not os.path.isdir(PARAMS):
        sys.exit(f"{PARAMS} missing: run law-tools/sync/openfisca-checkout.sh (the openfisca-france submodule)")
    commit = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() or "unknown"
    folders = []
    for pattern, mod, title in GROUPS:
        if pattern.endswith("/*"):
            base = pattern[:-2]
            for sub in sorted(os.listdir(os.path.join(PARAMS, base))):
                if os.path.isdir(os.path.join(PARAMS, base, sub)):
                    folders.append((f"{base}/{sub}", mod.format(ascii_slug(sub)), title.format(sub.replace("_", " "))))
        else:
            folders.append((pattern, mod, title))
    paths = []
    for f, _, _ in folders:
        for d, _, fs in os.walk(os.path.join(PARAMS, f)):
            paths += [os.path.join(d, x) for x in fs if x.endswith(".yaml")]
    return folders, load_all(sorted(paths)), commit


def plan():
    folders, data_of, commit = sources()
    out, summary = {}, []
    for folder, mod, title in folders:
        text, n, skipped = module(mod, title, folder, data_of, commit)
        out[os.path.join(OUT, mod.lower() + ".catala_fr")] = text
        summary.append((mod, folder, n, skipped))
    readme = ["# OpenFisca", "",
              "Parameters of [openfisca-france](https://github.com/openfisca/openfisca-france)",
              f"(AGPL-3.0), commit {commit}, as Catala modules: one module per folder,",
              "one scope per parameter. Written by `python3 -I law-tools/sync/openfisca.py sync`",
              "(except openfisca_comparaisons.catala_fr, written by hand): do not edit.", "",
              f"Values in force from {SINCE}. These are OpenFisca's data, not the text of the",
              "law, and only for comparison: an article in Catala is written from its official",
              "text, and no article module and no API function may use them (law.py check",
              "fails). `openfisca_comparaisons.catala_fr` checks articles against them.", "",
              "| Module | OpenFisca folder | Parameters | Left out |", "|---|---|---|---|"]
    readme += [f"| [{m}]({m.lower()}.catala_fr) | `{f}` | {n} | {s} |" for m, f, n, s in summary]
    out[os.path.join(OUT, "README.md")] = "\n".join(readme) + "\n"
    return out, summary


# Amounts and rates in the text of an article.
NUM = r"(\d{1,3}(?:[ \u00a0\u202f.]\d{3})+(?:,\d+)?|\d+(?:,\d+)?)"
# Rates: "6,9 %", "6,9 pour cent", and "6,8 points" (CSG, CGI 154 quinquies).
PERCENT = re.compile(NUM + r"\s*(?:%|pour cent|points?\b)")
EUROS = re.compile(NUM + r"\s*(millions?|milliards?)?\s*(?:d'|d’|de\s)?\s*(?:€|euros?\b)")


def number(s):
    return float(re.sub(r"[ \u00a0\u202f.]", "", s).replace(",", "."))


def amounts(text):
    """({percentages}, {amounts in euros}) written in a text."""
    pct = {number(m.group(1)) for m in PERCENT.finditer(text)}
    eur = set()
    for m in EUROS.finditer(text):
        k = {"million": 1e6, "millions": 1e6, "milliard": 1e9, "milliards": 1e9}.get(m.group(2) or "", 1)
        eur.add(number(m.group(1)) * k)
    return pct, eur


# "Article 219 du CGI", "art. L. 136-8 du code de la sécurité sociale":
# references given as titles, without a LEGIARTI link.
CODES = [(r"CGI|code g[ée]n[ée]ral des imp[ôo]ts", "CGI"), (r"CSS|code de la s[ée]curit[ée] sociale", "SECURITE_SOCIALE"),
         (r"code du travail", "TRAVAIL")]
TITLE_ARTICLE = re.compile(r"\b[Aa]rt(?:icle|\.)?s?\s+([LRD]\.?\s?)?(\d+(?:[-.]\d+)*(?:\s+(?:bis|ter|quater|quinquies|sexies|septies|octies|[A-Z]{1,2}))*)\b(.{0,80})")


def title_articles(meta):
    """(code, num) of the articles named in the titles of the references."""
    out = set()
    for t in re.findall(r'"title": "([^"]*)"', json.dumps(meta.get("reference") or {}, ensure_ascii=False)):
        for m in TITLE_ARTICLE.finditer(t):
            for pat, code in CODES:
                if re.search(pat, m.group(3) + " " + t if not re.search(r"\bloi\b|\bLoi\b", m.group(3)[:5]) else "", re.I):
                    out.add((code, (m.group(1) or "").replace(".", "").replace(" ", "") + m.group(2).replace(".", "-")))
                    break
    return out


def close(x, ys):
    return any(abs(x - y) <= 1e-6 * max(1, abs(x)) for y in ys)


def fmt(x):
    return (f"{x:,.6f}".rstrip("0").rstrip(".")).replace(",", " ").replace(".", ",")


# What a reading of the article concluded, for parameters audit finds
# absent: (pattern on the parameter, verdict). "Gap" means OpenFisca is out
# of date; the others explain why the figure is not in the article.
REVIEWED = [
    (r"\.ret_pl\.assurance_vieillesse\.sous_1_pss$",
     "Gap: D642-3, 1°, sets 8,73 % in its version in force since 2024-07-07 (LEGIARTI000049904651); 8,23 % before. Reported: test/openfisca/openfisca-france#2861."),
    (r"\.taux_attributions_gratuites_options$",
     "Gap: L137-13, II, 2°, sets 30 % in its version in force since 2025-03-01 (LEGIARTI000051284578); 20 % from 2018. Reported: test/openfisca/openfisca-france#2862."),
    (r"\.taxsal\.taux_maj$",
     "Not a gap: OpenFisca holds the increase over the 4,25 % rate (4,25 + 9,35 = 13,60 %, CGI 231, 2 bis)."),
    (r"\.csg\..*\bimposable\b",
     "Not a gap: the part of the CSG that is not deductible, the rate less the deductible part of CGI 154 quinquies."),
    (r"\.allegement_general\.",
     "Not a gap: the coefficients of the general reduction are computed from contribution rates, not written in L241-13."),
    (r"\.seuil_superieur_benefices_taux_intermediaire$",
     "Obsolete: the intermediate rate ends in OpenFisca on 2020-01-01, its threshold stays open; harmless."),
]


def reviewed(param):
    return next((v for pat, v in REVIEWED if re.search(pat, param)), "")


def audit_rows(today):
    """One row per parameter citing a code article: its value in force today
    (rates, amounts) against the current version of the article in LEGI."""
    import sqlite3
    db = sqlite3.connect(f"file:{LEGI_DB}?mode=ro", uri=True)
    folders, data_of, _ = sources()
    rows = []
    for folder, mod, _ in folders:
        for pname, _path, data in params(folder, data_of):
            meta = data.get("metadata") or {}
            ids = sorted(set(re.findall(r"LEGIARTI\d{12}", json.dumps(meta.get("reference") or {}))))
            keys = {db.execute("select code, num from art where id = ?", (i,)).fetchone() for i in ids} | title_articles(meta)
            keys = sorted(k for k in keys if k)
            if not keys:
                continue
            # The values to look for: a rate in percent or an amount in euros.
            unit = meta.get("unit") if "values" in data else meta.get("rate_unit", "/1")
            if "values" in data:
                ps = periods(data["values"])
                if not ps or ps[-1][1] is not None or isinstance(ps[-1][2], bool) or not isinstance(ps[-1][2], (int, float)):
                    continue
                since, wanted = ps[-1][0], [ps[-1][2]] if ps[-1][2] != 0 else []
            else:
                r = scale_param(pname, "X", data)
                if r is None:
                    continue
                rates = [(l.split("|")[1].strip(), l.split("|")[4].strip()) for l in r[2][2:]]
                last = [x for x in rates if x[0] == rates[-1][0]]
                since, wanted = last[0][0], [number(x[1]) for x in last if number(x[1]) != 0]
                unit = "/1"
            if unit not in ("/1", "currency") or not wanted:
                continue
            arts, pct, eur, newer = [], set(), set(), False
            for r in keys:
                v = db.execute("select id, debut, body from art where code = ? and num = ? and debut <= ? and fin > ? order by debut desc limit 1",
                               (r[0], r[1], today, today)).fetchone()
                if not v or (r[0], r[1], v[0]) in arts:
                    continue
                arts.append((r[0], r[1], v[0]))
                p, e = amounts(v[2] or "")
                pct |= p
                eur |= e
                newer = newer or v[1] > since
            if not arts:
                continue
            if unit == "/1":
                look, have = [w * 100 for w in wanted], pct
            else:
                look, have = wanted, eur
            missing = [w for w in look if not close(w, have)]
            status = "found" if not missing else ("absent" if have else "no figure")
            rows.append({"param": pname, "module": mod, "since": since, "unit": "%" if unit == "/1" else "€",
                         "values": look, "missing": missing, "have": sorted(have), "articles": arts,
                         "newer": newer, "status": status})
    return rows


def cmd_audit(args):
    import datetime
    today = args.date or datetime.date.today().isoformat()
    rows = audit_rows(today)
    by = {k: [r for r in rows if r["status"] == k] for k in ("absent", "no figure", "found")}

    def art(r):
        return ", ".join(f"{c} {n} ([{i}](https://www.legifrance.gouv.fr/codes/article_lc/{i}))" for c, n, i in r["articles"])

    out = ["# Audit of the OpenFisca parameters against LEGI", "",
           f"Written by `python3 -I law-tools/sync/openfisca.py audit --date {today}`: do not edit.", "",
           "For each imported parameter whose references cite a code article, its value",
           f"in force on {today} (a rate in percent, an amount in euros; for a scale, each",
           "non-zero rate) is looked for in the version of the cited articles in force on",
           "that date, in the LEGI database of the DILA. A value found there is likely right.",
           "A value absent from a text that has other figures of the same kind is a",
           "candidate gap: OpenFisca may be out of date, or the figure may come from another",
           "text. Each candidate is to be read against the article before anything else.",
           "Found only means the figure is written somewhere in the article. A parameter",
           "whose references cite no code article (only a law, or a title without an article",
           "number) is not audited.", "",
           f"- absent: {len(by['absent'])} parameters, of which {sum(1 for r in by['absent'] if reviewed(r['param']).startswith('Gap'))} confirmed gaps and {sum(1 for r in by['absent'] if not reviewed(r['param']))} not read yet",
           f"- no figure of that kind in the cited articles (set by another text): {len(by['no figure'])}",
           f"- found: {len(by['found'])}", ""]
    gaps = [r for r in by["absent"] if reviewed(r["param"]).startswith("Gap")]
    out += ["## Gaps confirmed by reading the article", ""]
    out += [f"- `{r['param']}`: {reviewed(r['param'])}" for r in gaps] or ["None."]
    out += ["", "## Absent from the cited articles", "",
            "Review: the conclusion of a reading of the article (REVIEWED in law-tools/sync/openfisca.py); empty: not read yet.", "",
            "| Parameter | OpenFisca value (since) | Figures of the articles | Articles | Review |", "|---|---|---|---|---|"]
    for r in sorted(by["absent"], key=lambda r: r["param"]):
        have = ", ".join(fmt(x) for x in r["have"][:12]) + (", ..." if len(r["have"]) > 12 else "")
        out.append(f"| `{r['param']}` | {', '.join(fmt(x) for x in r['missing'])} {r['unit']} ({r['since']}) | {have} {r['unit']} | {art(r)} | {reviewed(r['param'])} |")
    out += ["", "## No figure of that kind in the cited articles", "", "| Parameter | Value (since) | Articles |", "|---|---|---|"]
    for r in sorted(by["no figure"], key=lambda r: r["param"]):
        out.append(f"| `{r['param']}` | {', '.join(fmt(x) for x in r['values'])} {r['unit']} ({r['since']}) | {art(r)} |")
    out += ["", "## Found in the cited articles", "", "| Parameter | Value (since) | Articles |", "|---|---|---|"]
    for r in sorted(by["found"], key=lambda r: r["param"]):
        out.append(f"| `{r['param']}` | {', '.join(fmt(x) for x in r['values'])} {r['unit']} ({r['since']}) | {art(r)} |")
    open(os.path.join(OUT, "AUDIT.md"), "w").write("\n".join(out) + "\n")
    print(f"{len(rows)} parameters cite a code article: {len(by['absent'])} absent, {len(by['no figure'])} with no figure of that kind, {len(by['found'])} found")
    print("written test/openfisca/AUDIT.md")


def existing():
    if not os.path.isdir(OUT):
        return set()
    return {os.path.join(OUT, f) for f in os.listdir(OUT) if f not in HAND_WRITTEN}


def cmd_sync(args):
    want, summary = plan()
    os.makedirs(OUT, exist_ok=True)
    written = write_changed(want)
    removed = existing() - set(want)
    for p in removed:
        os.remove(p)
    for m, _f, n, s in summary:
        print(f"{m}: {n} parameters, {s} left out")
    print(f"{written} files written, {len(removed)} removed")


def cmd_check(args):
    want, _ = plan()
    stale = out_of_sync(want, existing())
    for p in stale[:20]:
        print("error:", rel(p), "is not what sync writes")
    print(f"openfisca: {len(want)} files compared with the OpenFisca parameters")
    sys.exit(1 if stale else 0)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = a.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync").set_defaults(fn=cmd_sync)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    au = sub.add_parser("audit", help="write test/openfisca/AUDIT.md: each parameter against the article it cites in LEGI")
    au.add_argument("--date", help="the date of the values and texts compared (default: today)")
    au.set_defaults(fn=cmd_audit)
    args = a.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
