"""List articles whose text changes in a date window, with the diff against the previous version.

  python3 -I changes.py sections [--code C] [--since 2026-01-01] [--until 2027-12-31] [--depth 4]
  python3 -I changes.py diff --code C [--path 'substring'] [--num N] [--since ..] [--until ..]
"""
import argparse, difflib, os, sqlite3
ROOT = os.environ.get("LEGI_ROOT") or os.path.expanduser("~/legal-data/legi")
db = sqlite3.connect(os.path.join(ROOT, "legi.sqlite"))
p = argparse.ArgumentParser()
p.add_argument("cmd"); p.add_argument("--code"); p.add_argument("--path"); p.add_argument("--num")
p.add_argument("--since", default="2026-01-01"); p.add_argument("--until", default="2027-12-31")
p.add_argument("--depth", type=int, default=4)
a = p.parse_args()
where = "debut between ? and ? and etat not like '%MORT_NE%'"; params = [a.since, a.until]
if a.code: where += " and code=?"; params.append(a.code)
if a.path: where += " and path like ?"; params.append(f"%{a.path}%")
if a.num: where += " and num=?"; params.append(a.num)
if a.cmd == "sections":
    rows = db.execute(f"select code, path, count(distinct num) from art where {where} group by code, path", params).fetchall()
    agg = {}
    for code, path, n in rows:
        k = (code, " > ".join(path.split(" > ")[:a.depth])); agg[k] = agg.get(k, 0) + n
    for (code, k), n in sorted(agg.items()): print(f"{n:5}  {code}  {k}")
elif a.cmd == "diff":
    for code, num, id_, debut, etat, body, nota in db.execute(f"select code,num,id,debut,etat,body,nota from art where {where} order by code,num,debut", params):
        prev = db.execute("select id, debut, body from art where code=? and num=? and debut<? and etat not like '%MORT_NE%' order by debut desc limit 1", (code, num, debut)).fetchone()
        print(f"\n=== {code} {num}  new {id_} from {debut} [{etat}]  prev {prev[0] + ' from ' + prev[1] if prev else 'NONE (new article)'}")
        if prev:
            d = list(difflib.unified_diff(prev[2].splitlines(), body.splitlines(), lineterm="", n=0))
            print("\n".join(l for l in d[2:] if not l.startswith("@@")) or "(text unchanged)")
        else:
            print(body[:3000])
        last = (nota or "").strip().splitlines()[-1:] 
        if last: print("NOTA: " + last[0][:400])
else: print(__doc__)
