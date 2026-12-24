#!/bin/sh
# Build and update the LEGI database the scripts read (law.py, openfisca.py audit...)
# from the DILA open data only: https://echanges.dila.gouv.fr/OPENDATA, no
# Légifrance site, no account. Run by .github/workflows/law-watch.yml, and by
# hand:
#
#   LEGI_ROOT=/data/legi JORF_ROOT=/data/jorf law-tools/sources/legi/fetch.sh
#
# LEGI_ROOT keeps the tree built from the archives: the codes in force
# (codes/), the texts listed in tracked.tsv and the titles of the uncodified
# texts (textes/), and the archives already applied (applied.txt, with
# JORF_ROOT/applied.txt). A run downloads only the daily archives not applied
# yet, applies them and rebuilds LEGI_ROOT/legi.sqlite from the tree: minutes.
# When the DILA publishes a new full archive (Freemium_*_global), or when
# tracked.tsv changes, it starts again from the full archives: hours.
# Archives are deleted once applied. Point LEGI_ROOT at a folder of its own:
# a rebuild deletes its codes, textes and legi.sqlite.
#
# The archives are read with bsdtar (tar on macOS, libarchive-tools on Linux):
# the scripts use its --include option.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
LEGI_ROOT="${LEGI_ROOT:-$HOME/legal-data/legi}"
JORF_ROOT="${JORF_ROOT:-$HOME/legal-data/jorf}"
export LEGI_ROOT JORF_ROOT
BASE=https://echanges.dila.gouv.fr/OPENDATA
PY="${PYTHON:-python3}"
STATE="$LEGI_ROOT/state.txt"
NL='
'

listing() { curl -sSf --retry 5 --retry-delay 30 -m 120 "$BASE/$1/"; }

# get <LEGI|JORF> <file>: download one archive unless it is already there.
get() {
  [ -s "$2" ] && return 0
  echo "download $(basename "$2")"
  curl -sSf --retry 5 --retry-delay 30 -o "$2.part" "$BASE/$1/$(basename "$2")"
  gzip -t "$2.part"
  mv "$2.part" "$2"
}

# full <listing> <legi|jorf>: the latest full archive.
full() { echo "$1" | grep -o "Freemium_$2_global_[0-9-]*\.tar\.gz" | sort -u | tail -1; }

# pending <listing> <LEGI|JORF> <full archive> <applied.txt>: the daily
# archives published after the full one and not applied yet, oldest first.
pending() {
  stamp="${3#Freemium_*_global_}"; stamp="${stamp%.tar.gz}"
  echo "$1" | grep -o "$2_[0-9-]*\.tar\.gz" | sort -u | while read -r f; do
    b="${f%.tar.gz}"
    [ "${b#$2_}" \> "$stamp" ] || continue
    grep -qxF "$f" "$4" 2>/dev/null || echo "$f"
  done
}

legi_listing="$(listing LEGI)"
jorf_listing="$(listing JORF)"
legi_full="$(full "$legi_listing" legi)"
jorf_full="$(full "$jorf_listing" jorf)"
[ -n "$legi_full" ] && [ -n "$jorf_full" ] || { echo "no full archive in $BASE/LEGI/ or $BASE/JORF/" >&2; exit 1; }
# tree: the layout of LEGI_ROOT. Raise it when the way the archives are
# applied changes, so the next run builds the tree again (2: the deletions of
# the daily archives apply to the uncodified texts too).
want="tree=2 legi=$legi_full jorf=$jorf_full tracked=$(cksum < "$HERE/tracked.tsv" | cut -d' ' -f1)"

mkdir -p "$LEGI_ROOT/full" "$LEGI_ROOT/daily" "$JORF_ROOT/full" "$JORF_ROOT/daily"
if [ -f "$STATE" ] && [ "$(cat "$STATE")" = "$want" ] && [ -d "$LEGI_ROOT/codes" ]; then
  mode=update
  legi_archives="" jorf_archives=""
else
  mode=rebuild
  rm -rf "$LEGI_ROOT/codes" "$LEGI_ROOT/textes" "$LEGI_ROOT/legi.sqlite" "$STATE" \
    "$LEGI_ROOT/applied.txt" "$JORF_ROOT/applied.txt"
  get LEGI "$LEGI_ROOT/full/$legi_full"
  get JORF "$JORF_ROOT/full/$jorf_full"
  legi_archives="$LEGI_ROOT/full/$legi_full" jorf_archives="$JORF_ROOT/full/$jorf_full"
fi
touch "$LEGI_ROOT/applied.txt" "$JORF_ROOT/applied.txt"
new_legi="$(pending "$legi_listing" LEGI "$legi_full" "$LEGI_ROOT/applied.txt")"
new_jorf="$(pending "$jorf_listing" JORF "$jorf_full" "$JORF_ROOT/applied.txt")"
for f in $new_legi; do get LEGI "$LEGI_ROOT/daily/$f"; legi_archives="$legi_archives$NL$LEGI_ROOT/daily/$f"; done
for f in $new_jorf; do get JORF "$JORF_ROOT/daily/$f"; jorf_archives="$jorf_archives$NL$JORF_ROOT/daily/$f"; done
echo "$mode: $(echo "$new_legi" | grep -c . || true) LEGI and $(echo "$new_jorf" | grep -c . || true) JORF daily archives to apply"

# The codes in force and the titles of the uncodified texts, archives in order.
echo "$legi_archives" | while read -r a; do
  [ -n "$a" ] || continue
  "$HERE/extract.sh" "$a"
done
"$PY" -I "$HERE/legi.py" index
# The texts of tracked.tsv: only the new archives, on top of what textes/ holds.
LEGI_ARCHIVES="$legi_archives" JORF_ARCHIVES="$jorf_archives"
export LEGI_ARCHIVES JORF_ARCHIVES
jorf_ids="$(awk -F'\t' '$1 == "jorf" { print $2 }' "$HERE/tracked.tsv")"
legi_ids="$(awk -F'\t' '$1 == "legi" { print $2 }' "$HERE/tracked.tsv")"
# shellcheck disable=SC2086
[ -z "$jorf_ids" ] || "$PY" -I "$HERE/textes.py" jorf $jorf_ids >/dev/null
"$PY" -I "$HERE/textes.py" titles
# shellcheck disable=SC2086
[ -z "$legi_ids" ] || "$PY" -I "$HERE/textes.py" extract $legi_ids

# Done: remember what was applied and drop the archives.
for f in $new_legi; do echo "$f" >> "$LEGI_ROOT/applied.txt"; rm -f "$LEGI_ROOT/daily/$f"; done
for f in $new_jorf; do echo "$f" >> "$JORF_ROOT/applied.txt"; rm -f "$JORF_ROOT/daily/$f"; done
rm -f "$LEGI_ROOT/full/$legi_full" "$JORF_ROOT/full/$jorf_full"
echo "$want" > "$STATE"
last="$(tail -1 "$LEGI_ROOT/applied.txt")"
echo "legi.sqlite: $(sqlite3 "$LEGI_ROOT/legi.sqlite" "SELECT count(*) FROM code") codes and texts, LEGI up to ${last:-$legi_full}"
