# sync/macos

The tools that need macOS: they read PDF files with Apple's frameworks
(PDFKit, CoreGraphics) and are compiled with `swiftc` when they run.

- `anc_lines.swift`: each text line of a PDF with its colour, weight, size
  and box on the page. `law-tools/sync/anc_lines.sh` builds and runs it on the ANC
  regulations (`$ANC_DIR/pdf`, read by `law-tools/sync/normes.py`) and on the tax
  forms (`ANC_DIR=~/legal-data/impots`, read by `law-tools/sync/formulaires.py`).
- `anc_styles.swift`: each string of a PDF page with its style (italics,
  bold), which PDFKit loses. `law-tools/sync/anc_styles.sh` runs it on the plan
  comptable général, read by `law-tools/sync/pcg_comptes.py`.
- `pdf_text.swift`: the plain text of a PDF, page by page, for
  `law-tools/sync/accords.py text`.

Only these extractions need a Mac. Their output lives in `~/legal-data`
(lines/, styles/, text/), and every other tool, `sync` and `check`
included, runs anywhere with Python 3.11 or later and its standard library.
The wrappers `anc_lines.sh` and `anc_styles.sh` are in `sync/`, next to
the scripts that read their output.
