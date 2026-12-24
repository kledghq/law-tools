# PDFs of the Journal officiel

Some article versions have no text in the DILA open data: annexes of an
arrêté (tables, models, forms) are only an image in the Journal officiel,
and LEGI and JORF say "Vous pouvez consulter l'image dans le fac-similé".
The open data does not carry the PDF of the JO, and Légifrance blocks
automated downloads, so each such PDF is saved here once, by hand:

    law-tools/sources/jo/<LEGIARTI or JORFARTI id>.pdf

named after the article version that points to it. `python3 -I
law-tools/sync/facsimiles.py` lists the versions held in the tree and says which
ones still miss their PDF; the law-watch workflow puts that list in
its report. A Catala rule written from an image quotes the PDF it was read
from.
