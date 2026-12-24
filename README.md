# Kledg law tools

The tools that keep [kledghq/law](https://github.com/kledghq/law) in step
with the law: they download the official sources, write the text of the law
into its tree, and check every article written in Catala against the text it
implements. The law repository holds the law and the npm package
`@kledg/law`; this one holds everything that reads the sources.

## Layout

| Folder | What it holds |
| --- | --- |
| `sources/<source>/` | How each source is downloaded, one folder per source: `legi/` (the LEGI and JORF databases of the DILA, the texts outside the codes in `tracked.tsv`), `jo/` (the PDFs of the Journal officiel saved by hand) |
| `sync/` | One script per part of the law tree, each with `sync` (write the tree from its source) and `check` (compare the tree, and the Catala, with the source) |
| `sync/lib/` | Helpers shared by the scripts |
| `sync/macos/` | The PDF readers that need macOS (PDFKit) |
| `tests/` | Unit tests of the scripts |
| `vendor/openfisca-france` | OpenFisca, pinned, for the comparison tests only: never a source |

| Script | Part of the law tree | Source |
| --- | --- | --- |
| `sync/law.py` | `codes/`, texts outside the codes, `modules/` | LEGI and JORF (DILA) |
| `sync/normes.py` | `normes/` | PDF of the Autorité des normes comptables |
| `sync/formulaires.py` | `formulaires/` | PDF of the forms and notices, impots.gouv.fr |
| `sync/accords.py` | `accords/` | KALI and LEGI (DILA), documents of Unédic, Agirc-Arrco, AGS |
| `sync/bofip.py` | `bofip/` | bofip-vigueur, data.economie.gouv.fr |
| `sync/eu.py` | `eu/` | Cellar, Publications Office of the EU |
| `sync/openfisca.py` | `test/openfisca/` | openfisca-france, compared, never a source |
| `sync/facsimiles.py` | | the article versions only an image in the JO |

## Use

Check out both repositories side by side:

```sh
git clone https://github.com/kledghq/law
git clone --recurse-submodules https://github.com/kledghq/law-tools
```

The scripts find the law in `LAW_REPO`, else in a folder `law` or
`kledg-law` next to this one. They need Python 3.11 or later and its
standard library only, and the source databases under `~/legal-data`:

```sh
sources/legi/fetch.sh                   # LEGI and JORF, then the daily archives since
python3 -I sync/law.py sync             # rewrite codes/ in the law
python3 -I sync/law.py check            # check the articles in Catala against LEGI
python3 -I sync/law.py implement <path> # start an article in Catala
```

## CI

Every pull request runs the unit tests and lint, and the checks of the law
tree with these tools on the main branch of kledghq/law, so a change here
cannot break the law unseen. The workflows of kledghq/law that follow the
law (one per source) check out this repository to run.

## Licence

[GNU AGPL 3.0](LICENSE), like the law repository.
