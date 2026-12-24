#!/bin/sh
# Writes $ANC_DIR/styles/<file>.tsv (default ~/legal-data/anc) for the PDF
# files of the plan comptable général: each string a page shows, with its
# style (I italics, B bold, N normal), read by law-tools/sync/pcg_comptes.py to
# tell the optional accounts of the list (italics) and the systems of the
# list before 2025 (bold: système abrégé; italics: système développé).
# Needs macOS (CoreGraphics, swiftc).
set -eu
dir=${ANC_DIR:-$HOME/legal-data/anc}
bin=$(mktemp -d)/anc_styles
swiftc -O "$(dirname "$0")/macos/anc_styles.swift" -o "$bin"
mkdir -p "$dir/styles"
for f in PCG--1er-janvier-2026 PCG_2019; do
  "$bin" "$dir/pdf/$f.pdf" "$dir/styles/$f.tsv"
done
echo "$(ls "$dir"/styles/*.tsv | wc -l | tr -d ' ') files in $dir/styles"
