"""Local lookup over the DILA LEGI extract: every code in force.

  python3 -I legi.py index                      rebuild ../legi.sqlite from ../codes
  python3 -I legi.py art CGI 269 [--date D]     article in force on D (default today)
  python3 -I legi.py id LEGIARTI000006309433    one version by id
  python3 -I legi.py search "terms" [--code CGI] [--date D] [--limit N]
  python3 -I legi.py history CGI 269            every version with its dates
  python3 -I legi.py codes                      every code: alias, LEGITEXT id, title

Codes are named by alias: the short names below for the first codes
tracked, else the title without "Code" and its articles (CIVIL, TRAVAIL,
SECURITE_SOCIALE...). The table code(alias, cid, title) lists them.
"""
import argparse, datetime, os, re, sqlite3, sys, unicodedata, xml.etree.ElementTree as ET

ROOT = os.environ.get("LEGI_ROOT") or os.path.expanduser("~/legal-data/legi")
DB = os.path.join(ROOT, "legi.sqlite")
CODES = {
    "LEGITEXT000006069577": "CGI",
    "LEGITEXT000006069568": "CGIAN1",
    "LEGITEXT000006069569": "CGIAN2",
    "LEGITEXT000006069574": "CGIAN3",
    "LEGITEXT000006069576": "CGIAN4",
    "LEGITEXT000006069583": "LPF",
    "LEGITEXT000005634379": "CCOM",
    "LEGITEXT000044595989": "CIBS",
}
ALIASES = {"CGI": "CGI", "ANNEXE1": "CGIAN1", "ANNEXE2": "CGIAN2", "ANNEXE3": "CGIAN3",
           "ANNEXE4": "CGIAN4", "LPF": "LPF", "COMMERCE": "CCOM", "CCOM": "CCOM", "CIBS": "CIBS"}


def alias_of(cid, title):
    if cid in CODES:
        return CODES[cid]
    s = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().upper()
    s = re.sub(r"[^A-Z0-9]+", "_", s).strip("_")
    s = re.sub(r"^CODE_(DE_LA_|DE_L_|DES_|DU_|DE_|D_)?", "", s)
    return s or cid


def text_of(el):
    if el is None:
        return ""
    s = ET.tostring(el, encoding="unicode", method="html")
    s = re.sub(r"<br\s*/?>|</p>|</div>|</tr>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def index():
    if os.path.exists(DB):
        os.remove(DB)
    db = sqlite3.connect(DB)
    db.execute("""CREATE TABLE art(id TEXT PRIMARY KEY, code TEXT, num TEXT, etat TEXT,
                  debut TEXT, fin TEXT, path TEXT, body TEXT, nota TEXT)""")
    db.execute("CREATE INDEX art_num ON art(code, num)")
    db.execute("CREATE TABLE code(alias TEXT PRIMARY KEY, cid TEXT UNIQUE, title TEXT)")
    codes = {}
    db.execute("CREATE VIRTUAL TABLE fts USING fts5(id UNINDEXED, num, path, body, tokenize='unicode61 remove_diacritics 2')")
    n = 0
    for dirpath, _, files in os.walk(os.path.join(ROOT, "codes")):
        for f in files:
            if not f.startswith("LEGIARTI") or not f.endswith(".xml"):
                continue
            r = ET.parse(os.path.join(dirpath, f)).getroot()
            ma = r.find("META/META_SPEC/META_ARTICLE")
            txt = r.find("CONTEXTE/TEXTE")
            cid = txt.get("cid") if txt is not None else ""
            if cid not in codes:
                titles = [t for t in txt.findall("TITRE_TXT") if t.text] if txt is not None else []
                title = max(titles, key=lambda t: t.get("fin") or "").text.strip() if titles else cid
                codes[cid] = (alias_of(cid, title), title)
            code = codes[cid][0]
            crumbs, tm = [], (txt.find("TM") if txt is not None else None)
            while tm is not None:
                t = tm.find("TITRE_TM")
                if t is not None and t.text:
                    crumbs.append(t.text.strip())
                tm = tm.find("TM")
            row = (r.findtext("META/META_COMMUN/ID"), code, (ma.findtext("NUM") or "").strip(),
                   ma.findtext("ETAT") or "", ma.findtext("DATE_DEBUT") or "", ma.findtext("DATE_FIN") or "",
                   " > ".join(crumbs), text_of(r.find("BLOC_TEXTUEL/CONTENU")), text_of(r.find("NOTA/CONTENU")))
            db.execute("INSERT OR REPLACE INTO art VALUES (?,?,?,?,?,?,?,?,?)", row)
            db.execute("INSERT INTO fts VALUES (?,?,?,?)", (row[0], row[2], row[6], row[7]))
            n += 1
    seen = {}
    for cid, (alias, title) in sorted(codes.items()):
        if alias in seen:
            sys.exit(f"alias {alias} for both {seen[alias]} and {cid}: add one to CODES")
        seen[alias] = cid
        db.execute("INSERT INTO code VALUES (?,?,?)", (alias, cid, title))
    db.commit()
    print(f"{len(codes)} codes,", end=" ")
    print(f"indexed {n} article versions into {DB}")


def show(row):
    id_, code, num, etat, debut, fin, path, body, nota = row
    print(f"{code} art. {num}  [{etat}]  {debut} -> {fin}  {id_}")
    print(f"https://www.legifrance.gouv.fr/codes/article_lc/{id_}")
    if path:
        print(path)
    print()
    print(body)
    if nota:
        print("\nNOTA :\n" + nota)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd")
    p.add_argument("args", nargs="*")
    p.add_argument("--date", default=datetime.date.today().isoformat())
    p.add_argument("--code")
    p.add_argument("--limit", type=int, default=10)
    a = p.parse_args()
    if a.cmd == "index":
        return index()
    db = sqlite3.connect(DB)
    if a.cmd == "codes":
        for r in db.execute("SELECT alias, cid, title FROM code ORDER BY alias"):
            print(*r, sep="  ")
        return
    if a.cmd == "id":
        row = db.execute("SELECT * FROM art WHERE id=?", (a.args[0],)).fetchone()
        return show(row) if row else sys.exit("not found")
    if a.cmd in ("art", "history"):
        code = ALIASES.get(a.args[0].upper(), a.args[0].upper())
        num = " ".join(a.args[1:])
        if a.cmd == "history":
            for r in db.execute("SELECT id, etat, debut, fin FROM art WHERE code=? AND num=? ORDER BY debut", (code, num)):
                print(*r, sep="  ")
            return
        row = db.execute("SELECT * FROM art WHERE code=? AND num=? AND debut<=? AND fin>? ORDER BY debut DESC",
                         (code, num, a.date, a.date)).fetchone()
        return show(row) if row else sys.exit(f"no version of {code} {num} in force on {a.date}")
    if a.cmd == "search":
        q = " ".join(a.args)
        sql = """SELECT art.code, art.num, art.id, art.path, snippet(fts, 3, '[', ']', ' ... ', 24)
                 FROM fts JOIN art ON art.id = fts.id
                 WHERE fts MATCH ? AND art.debut<=? AND art.fin>?"""
        params = [q, a.date, a.date]
        if a.code:
            sql += " AND art.code=?"
            params.append(ALIASES.get(a.code.upper(), a.code.upper()))
        sql += " ORDER BY bm25(fts) LIMIT ?"
        params.append(a.limit)
        for code, num, id_, path, snip in db.execute(sql, params):
            print(f"{code} {num}  {id_}\n  {path}\n  {snip}\n")
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
