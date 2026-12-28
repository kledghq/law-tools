import os
import unittest

from helpers import TempDir, write_tree

import eu

XHTML = """<html xmlns="http://www.w3.org/1999/xhtml"><body>
<div class="eli-subdivision" id="tis_I"><p class="title-division-1">TITRE I</p>
<p class="title-division-2">OBJET</p>
<div class="eli-subdivision" id="art_1"><p class="title-article-norm">Article premier</p>
<div class="norm"><span class="no-parag">1.</span><div class="norm">Le texte ►M1 modifié ◄ ici .</div></div>
<div class="norm">Un paragraphe sans bloc</div>
</div>
<div class="eli-subdivision" id="art_2"><p class="title-article-norm">Article 369 octies</p>
<p class="norm">Les traités cessent du Conseil () d'être applicables.</p>
</div></div></body></html>"""


class HelpersTest(unittest.TestCase):
    def test_number_of(self):
        self.assertEqual(eu.number_of("Article 369 octies"), "369_octies")
        self.assertEqual(eu.number_of("Article premier"), "1")

    def test_level_number(self):
        self.assertEqual(eu.level_number("XII"), "xii")
        self.assertEqual(eu.level_number("PREMIER"), "i")
        self.assertEqual(eu.level_number("DEUXIÈME"), "ii")

    def test_clean_drops_markers_and_empty_calls(self):
        self.assertEqual(eu.clean("►M135 un texte ◄ ▼B suite ———— ici ."), "un texte suite ici.")
        self.assertEqual(eu.clean("du Conseil (), à titre"), "du Conseil, à titre")

    def test_url_of(self):
        self.assertEqual(eu.url_of("02006L0112-20210701"),
                         "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:02006L0112-20210701")

    def test_wanted_from_the_version_in_force_on_since(self):
        dates = ["20180101", "20180823", "20190207", "20210315"]
        self.assertEqual(eu.wanted(dates), ["20180823", "20190207", "20210315"])
        self.assertEqual(eu.wanted(dates, "2019-02-01"), ["20190207", "20210315"])

    def test_heading_regexes(self):
        m = eu.HEADING.match("### Version consolidée du 2021-07-01 au 2030-07-01 | CELEX 02006L0112-20210701")
        self.assertEqual(m.groups(), ("2021-07-01", "2030-07-01", "02006L0112-20210701"))
        m = eu.HEADING.match("### Version du 2020-02-01 | CELEX 12020W/TXT")
        self.assertEqual(m.groups(), ("2020-02-01", None, "12020W/TXT"))
        self.assertIsNone(eu.NOTE.match("### Version du 2020-02-01 | CELEX 12020W/TXT"))
        self.assertEqual(eu.NOTE.match("### Avis relatif à l'entrée en vigueur | CELEX 52020XG0131(01)").groups(),
                         ("Avis relatif à l'entrée en vigueur", "52020XG0131(01)"))


class ParseTest(TempDir, unittest.TestCase):
    def test_articles_and_their_text(self):
        f = os.path.join(self.tmp, "a.xhtml")
        write_tree(self.tmp, {"a.xhtml": XHTML})
        items = {relp: body for relp, _, _, body in eu.parse(f)}
        self.assertEqual(sorted(items), ["titre_i/article_1.md", "titre_i/article_369_octies.md"])
        # A paragraph that holds only text is kept.
        self.assertIn("Un paragraphe sans bloc", items["titre_i/article_1.md"])
        self.assertIn("Le texte modifié ici.", items["titre_i/article_1.md"])
        self.assertEqual(items["titre_i/article_369_octies.md"], "Les traités cessent du Conseil d'être applicables.")


if __name__ == "__main__":
    unittest.main()
