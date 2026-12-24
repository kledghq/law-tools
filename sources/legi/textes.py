"""Uncodified texts (lois, ordonnances, décrets, arrêtés) from the DILA LEGI dump.

  python3 -I textes.py titles                 index ../textes/**/texte/version/*.xml into table texte
  python3 -I textes.py find "loi 2025-127"    look a text up by nature and number, or by nature and date
  python3 -I textes.py extract CID...         extract the articles of these texts from the full archive
                                              (then the daily archives) into ../textes, and index them
                                              into table art, code = the text's alias (LOI_2025_127...)
  python3 -I textes.py reindex                re-index the articles of every extracted text (after legi.py index)
  python3 -I textes.py jorf JORFTEXT...        texts only in the Journal officiel (not consolidated in LEGI):
                                              copy them from the JORF dump (../../jorf/full) into
                                              ../textes/jorf/<id>/, index their title and articles
  python3 -I textes.py refresh                after a LEGI update: new titles from the daily archives, the
                                              tracked texts extracted again, everything re-indexed

Articles of a text get code = its alias in table art, so legi.py art LOI_2025_127 62
and the kledg-law scripts read them like a code's articles.
"""
import glob, os, re, sqlite3, subprocess, sys, tempfile, unicodedata, xml.etree.ElementTree as ET

ROOT = os.environ.get("LEGI_ROOT") or os.path.expanduser("~/legal-data/legi")
DB = os.path.join(ROOT, "legi.sqlite")
TEXTES = os.path.join(ROOT, "textes")
JORF_ROOT = os.environ.get("JORF_ROOT") or os.path.join(os.path.dirname(ROOT), "jorf")
JORF_DUMP = os.path.join(JORF_ROOT, "full")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def archives_from(env, default):
    """The archives to read: the newline-separated list in $env when it is set
    (fetch.sh passes only the archives not applied yet), else default."""
    v = os.environ.get(env)
    if v is None:
        return default
    return [a for a in v.splitlines() if a.strip()]
from legi import text_of  # noqa: E402


def delete_listed(tmp):
    """Apply the deletions a daily archive lists (liste_suppression_legi.dat
    for files, liste_suppression_legi_dossier.dat for folders, "<path> D";
    extracted under tmp) to the uncodified texts in textes/. A text the DILA
    moves, from TNC_non_vigueur to TNC_en_vigueur when it comes into force,
    is listed deleted at its old place: without this, both copies stay and
    the index may point at the old one, with no articles."""
    for lst in glob.glob(os.path.join(tmp, "**", "liste_suppression_legi*.dat"), recursive=True):
        with open(lst, encoding="utf-8", errors="replace") as f:
            for line in f:
                p = (line.split() or [""])[0]
                if not re.match(r"legi/global/code_et_TNC_[a-z_]+/TNC_[a-z_]+/.+", p) or ".." in p.split("/"):
                    continue
                target = os.path.join(TEXTES, p)
                subprocess.run(["rm", "-rf", target, target + ".xml"], check=True)

MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre"]


def db_open():
    db = sqlite3.connect(DB)
    db.execute("""CREATE TABLE IF NOT EXISTS texte(cid TEXT PRIMARY KEY, jorf TEXT, nature TEXT, num TEXT,
                  nor TEXT, date_texte TEXT, titre TEXT, titrefull TEXT, etat TEXT, debut TEXT, fin TEXT,
                  dir TEXT, alias TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS texte_num ON texte(nature, num)")
    db.execute("CREATE INDEX IF NOT EXISTS texte_date ON texte(nature, date_texte)")
    db.execute("CREATE TABLE IF NOT EXISTS code(alias TEXT PRIMARY KEY, cid TEXT UNIQUE, title TEXT)")
    return db


def alias_of(nature, num, date, cid):
    nature = unicodedata.normalize("NFKD", nature or "TEXTE").encode("ascii", "ignore").decode().upper()
    if num:
        return f"{nature}_{re.sub(r'[^0-9A-Za-z]+', '_', num).strip('_').upper()}"
    return f"{nature}_{date.replace('-', '_')}_{cid[-6:]}"


def titles():
    db = db_open()
    db.execute("DELETE FROM texte")
    # A text may have several version files (one per consolidated version,
    # LEGITEXT...): keep the one that starts last, then the one filed in
    # force, whatever order the file system lists them in, so the title and
    # the folder do not depend on it.
    best = {}
    for f in glob.iglob(os.path.join(TEXTES, "**/texte/version/*.xml"), recursive=True):
        r = ET.parse(f).getroot()
        cid = r.findtext("META/META_SPEC/META_TEXTE_CHRONICLE/CID")
        key = (r.findtext("META/META_SPEC/META_TEXTE_VERSION/DATE_DEBUT") or "", "/TNC_en_vigueur/" in f, f)
        if cid not in best or key > best[cid][0]:
            best[cid] = (key, f)
    n = 0
    for _, f in best.values():
        r = ET.parse(f).getroot()
        c = r.find("META/META_SPEC/META_TEXTE_CHRONICLE")
        v = r.find("META/META_SPEC/META_TEXTE_VERSION")
        cid = c.findtext("CID")
        m = re.search(r"/(JORFTEXT\d+|LEGITEXT\d+)/texte/", f)
        nature = r.findtext("META/META_COMMUN/NATURE") or ""
        num = (c.findtext("NUM") or "").strip()
        date = c.findtext("DATE_TEXTE") or ""
        d = f.split("/texte/version/")[0]
        debut, etat = v.findtext("DATE_DEBUT") or "", v.findtext("ETAT") or ""
        if (r.findtext("META/META_COMMUN/ORIGINE") or "") == "JORF" and not etat:
            # Not consolidated: the text as published, in force from its publication.
            debut, etat = c.findtext("DATE_PUBLI") or date, "JORF"
        db.execute("INSERT OR REPLACE INTO texte VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (cid, m.group(1) if m else "", nature, num, c.findtext("NOR") or "", date,
                    " ".join((v.findtext("TITRE") or "").split()), " ".join((v.findtext("TITREFULL") or "").split()),
                    etat, debut, v.findtext("DATE_FIN") or "",
                    os.path.relpath(d, TEXTES), alias_of(nature, num, date, cid)))
        n += 1
    db.commit()
    print(f"indexed {n} texts")


def find(q, db=None):
    """'loi 2025-127', 'décret 2024-152', 'arrêté 2023-03-27' or 'arrêté du 27 mars 2023'."""
    db = db or db_open()
    q = q.lower().replace("n°", " ").strip()
    m = re.match(r"(loi|ordonnance|décret|decret|arrêté|arrete)\s+(?:du\s+)?(.+)", q)
    if not m:
        return []
    nature = {"loi": "LOI", "ordonnance": "ORDONNANCE", "décret": "DECRET", "decret": "DECRET",
              "arrêté": "ARRETE", "arrete": "ARRETE"}[m.group(1)]
    rest = m.group(2).strip()
    d = re.match(r"(\d{1,2})(?:er)?\s+([a-zéû]+)\s+(\d{4})", rest)
    if d and d.group(2) in MONTHS:
        date = f"{d.group(3)}-{MONTHS.index(d.group(2)) + 1:02d}-{int(d.group(1)):02d}"
        rows = db.execute("SELECT * FROM texte WHERE nature=? AND date_texte=?", (nature, date)).fetchall()
    elif re.match(r"\d{4}-\d{2}-\d{2}$", rest):
        rows = db.execute("SELECT * FROM texte WHERE nature=? AND date_texte=?", (nature, rest)).fetchall()
    else:
        rows = db.execute("SELECT * FROM texte WHERE nature=? AND num=?", (nature, rest.split()[0])).fetchall()
    return rows


def index_articles(db, cid):
    dir_, alias, titre, t_etat, t_debut = db.execute(
        "SELECT dir, alias, titrefull, etat, debut FROM texte WHERE cid=?", (cid,)).fetchone()
    db.execute("DELETE FROM art WHERE code=?", (alias,))
    db.execute("INSERT OR REPLACE INTO code VALUES (?,?,?)", (alias, cid, titre))
    n = 0
    for f in glob.iglob(os.path.join(TEXTES, dir_, "article", "**", "*ARTI*.xml"), recursive=True):
        r = ET.parse(f).getroot()
        ma = r.find("META/META_SPEC/META_ARTICLE")
        crumbs, tm = [], r.find("CONTEXTE/TEXTE/TM")
        while tm is not None:
            t = tm.find("TITRE_TM")
            if t is not None and t.text:
                crumbs.append(t.text.strip())
            tm = tm.find("TM")
        etat, debut = ma.findtext("ETAT") or "", ma.findtext("DATE_DEBUT") or ""
        if t_etat == "JORF":
            etat, debut = "VIGUEUR", (t_debut if debut in ("", "2999-01-01") else debut)
        row = (r.findtext("META/META_COMMUN/ID"), alias, (ma.findtext("NUM") or "").strip(),
               etat, debut, ma.findtext("DATE_FIN") or "",
               " > ".join(crumbs), text_of(r.find("BLOC_TEXTUEL/CONTENU")), text_of(r.find("NOTA/CONTENU")))
        db.execute("INSERT OR REPLACE INTO art VALUES (?,?,?,?,?,?,?,?,?)", row)
        try:
            db.execute("INSERT INTO fts VALUES (?,?,?,?)", (row[0], row[2], row[6], row[7]))
        except sqlite3.OperationalError:
            pass
        n += 1
    return alias, n


def extract(cids):
    db = db_open()
    dirs = []
    for cid in cids:
        row = db.execute("SELECT dir FROM texte WHERE cid=?", (cid,)).fetchone()
        if not row:
            sys.exit(f"unknown text {cid}: run titles first")
        dirs.append(row[0])
    archives = archives_from("LEGI_ARCHIVES", sorted(glob.glob(os.path.join(ROOT, "full", "*.tar.gz"))) + sorted(glob.glob(os.path.join(ROOT, "daily", "*.tar.gz"))))
    for a in archives:
        args = ["tar", "-xzf", a, "-C", TEXTES, "--include=*liste_suppression_legi*.dat"]
        for d in dirs:
            # Wherever the DILA files the text (TNC_en_vigueur or
            # TNC_non_vigueur): its folder ends in its id.
            text_id = d.rstrip("/").rsplit("/", 1)[-1]
            args += [f"--include=legi/global/*/{text_id}/*", f"--include=*/legi/global/*/{text_id}/*"]
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            args[4] = tmp
            subprocess.run(args, stderr=subprocess.DEVNULL)
            for g in glob.glob(os.path.join(tmp, "**/legi/global"), recursive=True):
                subprocess.run(["rsync", "-a", g + "/", os.path.join(TEXTES, "legi", "global") + "/"], check=True)
            delete_listed(tmp)
    for cid in cids:
        alias, n = index_articles(db, cid)
        print(f"{alias}: {n} article versions")
    db.commit()


def jorf(ids):
    """Copy JORF-only texts (version, struct, articles) from the JORF dump into ../textes/jorf/<id>/.

    The dump is the full archive then the daily ones after it (JORF_ROOT/full
    and JORF_ROOT/daily), applied in order so a later archive wins. With
    JORF_ARCHIVES set, only those archives are read, on top of the copies
    already in ../textes/jorf (an update)."""
    full = sorted(glob.glob(os.path.join(JORF_DUMP, "*.tar.gz")))
    archives = archives_from("JORF_ARCHIVES", full[-1:] + sorted(glob.glob(os.path.join(JORF_ROOT, "daily", "*.tar.gz"))))
    seed = os.path.join(TEXTES, "jorf")
    if not archives and not os.path.isdir(seed):
        sys.exit(f"no JORF dump in {JORF_DUMP}")
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        merged = os.path.join(tmp, "merged")
        os.makedirs(merged)
        if os.path.isdir(seed):
            subprocess.run(["cp", "-R", seed, os.path.join(merged, "seed")], check=True)

        def pull(patterns):
            for n, a in enumerate(archives):
                part = os.path.join(tmp, f"part{n}")
                os.makedirs(part)
                subprocess.run(["tar", "-xzf", a, "-C", part, *[f"--include={p}" for p in patterns]], stderr=subprocess.DEVNULL)
                for g in glob.glob(os.path.join(part, "**/jorf/global"), recursive=True):
                    subprocess.run(["rsync", "-a", g + "/", merged + "/"], check=True)
                subprocess.run(["rm", "-rf", part], check=True)

        def newest(pattern):
            # A copy from an archive read now wins over the one kept from before.
            found = glob.glob(os.path.join(merged, pattern), recursive=True)
            return sorted(found, key=lambda f: f.startswith(os.path.join(merged, "seed") + os.sep))

        pull([f"*/texte/{k}/*/{i}.xml" for i in ids for k in ("version", "struct")])
        arts = {}
        for i in ids:
            s = newest(f"**/texte/struct/**/{i}.xml")
            if not s:
                sys.exit(f"{i} not in the JORF dump")
            arts[i] = sorted(set(re.findall(r"JORFARTI\d{12}", open(s[0], encoding="utf-8").read())))
        allarts = [a for v in arts.values() for a in v]
        if allarts:
            pull([f"*/article/*/{a}.xml" for a in allarts])
        for i in ids:
            d = os.path.join(TEXTES, "jorf", i)
            for k in ("version", "struct"):
                os.makedirs(os.path.join(d, "texte", k), exist_ok=True)
                src = newest(f"**/texte/{k}/**/{i}.xml")[0]
                subprocess.run(["cp", src, os.path.join(d, "texte", k, f"{i}.xml")], check=True)
            os.makedirs(os.path.join(d, "article"), exist_ok=True)
            for a in arts[i]:
                src = newest(f"**/article/**/{a}.xml")
                if src:
                    subprocess.run(["cp", src[0], os.path.join(d, "article", f"{a}.xml")], check=True)
    titles()
    db = db_open()
    for i in ids:
        alias, n = index_articles(db, i)
        print(f"{alias}: {n} articles (JORF)")
    db.commit()


def reindex():
    db = db_open()
    for cid in tracked(db):
        alias, n = index_articles(db, cid)
        print(f"{alias}: {n}")
    db.commit()


def tracked(db):
    return [r[0] for r in db.execute("SELECT cid FROM texte WHERE alias IN (SELECT alias FROM code)")]


def refresh():
    for a in sorted(glob.glob(os.path.join(ROOT, "daily", "*.tar.gz"))):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            subprocess.run(["tar", "-xzf", a, "-C", tmp, "--include=*/TNC_*/*/texte/version/*",
                            "--include=*liste_suppression_legi*.dat"], stderr=subprocess.DEVNULL)
            for g in glob.glob(os.path.join(tmp, "**/legi/global"), recursive=True):
                subprocess.run(["rsync", "-a", g + "/", os.path.join(TEXTES, "legi", "global") + "/"], check=True)
            delete_listed(tmp)
    db = db_open()
    keep = tracked(db)
    db.close()
    titles()
    if keep:
        extract(keep)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "titles":
        return titles()
    if cmd == "find":
        for r in find(" ".join(args)):
            print(r[0], r[2], r[3] or "-", r[5], r[8], r[12], "|", r[7][:160])
        return
    if cmd == "extract":
        return extract(args)
    if cmd == "jorf":
        return jorf(args)
    if cmd == "reindex":
        return reindex()
    if cmd == "refresh":
        return refresh()
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
