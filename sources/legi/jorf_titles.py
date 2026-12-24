"""Stream the JORF dump once and write id<TAB>date<TAB>nature<TAB>title for every text version."""
import re, sys, tarfile
src, out = sys.argv[1], sys.argv[2]
pat = {k: re.compile(rb'<%s>([^<]*)</%s>' % (k.encode(), k.encode())) for k in ('ID', 'DATE_PUBLI', 'NATURE', 'TITREFULL')}
n = 0
with tarfile.open(src, 'r|gz') as t, open(out, 'w') as o:
    for m in t:
        if not m.isfile() or '/texte/version/' not in m.name: continue
        b = t.extractfile(m).read()
        v = [(p.search(b).group(1).decode('utf-8', 'replace').strip() if p.search(b) else '') for p in pat.values()]
        o.write('\t'.join(x.replace('\t', ' ').replace('\n', ' ') for x in v) + '\n'); n += 1
print(n, 'texts')
