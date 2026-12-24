#!/bin/sh
# Turns the ANC PDF files of $ANC_DIR/pdf (default ~/legal-data/anc) into
# $ANC_DIR/lines/<file>.tsv, one line of text per row with its page, colour
# class (N black: regulation, D blue: ANC commentary, G grey: page furniture),
# weight, size and box on the page (a table row is several lines with the
# same top, one per cell), read by law-tools/sync/normes.py. Needs macOS (PDFKit, swiftc).
set -eu
dir=${ANC_DIR:-$HOME/legal-data/anc}
bin=$(mktemp -d)/anc_lines
swiftc -O "$(dirname "$0")/macos/anc_lines.swift" -o "$bin"
mkdir -p "$dir/lines"
for f in "$dir"/pdf/*.pdf; do
  "$bin" "$f" "$dir/lines/$(basename "$f" .pdf).tsv"
done
echo "$(ls "$dir"/lines/*.tsv | wc -l | tr -d ' ') files in $dir/lines"
