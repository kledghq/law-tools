#!/usr/bin/env python3
"""Article versions held in the tree whose text is only an image in the Journal officiel.

  python3 -I law-tools/sync/facsimiles.py [--legi DB] [--markdown]

Some articles, mostly the annexes of an arrêté (tables, models, forms), have
no text in LEGI or JORF: the open data only says "Vous pouvez consulter
l'image dans le fac-similé du JO ...". The image is in the PDF of the Journal
officiel, which the DILA open data does not carry. Each such version needs
its PDF saved once, by hand, as law-tools/sources/jo/<LEGIARTI or JORFARTI id>.pdf
(from legifrance.gouv.fr, "Version PDF" of the JO issue named in the
article). This lists the versions quoted in the tree (codes/, normes/,
formulaires/...: every "### Version ... | <id>" heading) and says which ones
have their PDF. Exit 0 either way: the law-watch workflow puts the list in its
report.
"""

import argparse
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib.paths import LEGI_DB, ROOT, TOOLS, rel  # noqa: E402

SKIP = {"node_modules", "_build", "_targets", "vendor", "dist", "modules", ".git", "src", "test"}
HEADING = re.compile(r"^###\s.*\|\s*((?:LEGI|JORF)ARTI\d{12})\s*$", re.M)
# The sentence the DILA puts in place of an image, with the address of the PDF.
FACSIMILE = re.compile(r"(?:consulter l'image|consulter le fac-similé|formule non reproduite)[^\n]*?(?:https?://\S+|$)", re.I | re.M)


def held_ids():
    ids = {}
    for dirpath, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
        for f in files:
            if f.endswith((".md", ".catala_fr")):
                p = os.path.join(dirpath, f)
                for i in HEADING.findall(open(p, encoding="utf-8").read()):
                    ids.setdefault(i, rel(p))
    return ids


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--legi", default=LEGI_DB)
    a.add_argument("--markdown", action="store_true")
    args = a.parse_args()
    if not os.path.exists(args.legi):
        sys.exit(f"LEGI database not found at {args.legi}")
    db = sqlite3.connect(args.legi)
    rows = []
    for i, where in sorted(held_ids().items(), key=lambda x: x[1]):
        r = db.execute("SELECT code, num, debut, body FROM art WHERE id=?", (i,)).fetchone()
        m = FACSIMILE.search(r[3]) if r else None
        if not m:
            continue
        have = os.path.exists(os.path.join(TOOLS, "sources", "jo", f"{i}.pdf"))
        rows.append((have, i, r[0], r[1], r[2], where, re.sub(r"\s+", " ", m.group(0)).strip()))
    missing = [r for r in rows if not r[0]]
    if args.markdown:
        print(f"{len(rows)} article versions are only an image in the JO; {len(missing)} have no PDF in law-tools/sources/jo/.\n")
        if missing:
            print("| Article | Version | From | File | JO |\n|---|---|---|---|---|")
            for _, i, code, num, debut, where, jo in missing:
                print(f"| {code} {num} | [{i}](https://www.legifrance.gouv.fr/codes/article_lc/{i}) | {debut} | `{where}` | {jo} |")
    else:
        for have, i, code, num, debut, where, jo in rows:
            print(f"{'ok     ' if have else 'missing'} {i} {code} {num} from {debut}  {where}\n        {jo}")
        print(f"{len(rows)} image-only versions, {len(missing)} without their PDF in law-tools/sources/jo/")


if __name__ == "__main__":
    main()
