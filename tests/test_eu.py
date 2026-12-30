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

# The act as published: one document of the Official Journal for the act,
# the protocol and each of its annexes, the protocol numbering its articles
# from 1 again.
OJ = """<html xmlns="http://www.w3.org/1999/xhtml"><body>
<div id="d1"><div class="eli-container"><div class="eli-subdivision" id="prt_I">
<div class="eli-subdivision" id="art_1"><p class="oj-ti-art">Article premier</p>
<div class="eli-title"><p class="oj-sti-art">Objectif</p></div><p class="oj-normal">L'accord.</p></div></div></div></div>
<div id="d2"><div class="eli-container"><p class="oj-doc-ti">PROTOCOLE SUR X</p>
<div class="eli-subdivision" id="art_1"><p class="oj-ti-art">Article 1</p>
<div class="eli-title"><p class="oj-sti-art">Objectifs</p></div><p class="oj-normal">Le protocole.</p></div></div></div>
<div id="d3"><div class="eli-container" id="anx_1"><p class="oj-doc-ti">ANNEXE 1</p>
<p class="oj-ti-grseq-1">ACTES VISÉS</p><p class="oj-normal">— Directive 2006/112/CE</p></div></div>
<div id="d4"><div class="eli-container"><p class="oj-doc-ti">PROTOCOLE SUR Y</p>
<div class="eli-subdivision" id="art_1"><p class="oj-ti-art">Article 1</p><p class="oj-normal">Autre.</p></div></div></div>
</body></html>"""

# A consolidated version: the protocol's title, articles and annexes as
# paragraphs, up to the next protocol.
FLAT = """<html xmlns="http://www.w3.org/1999/xhtml"><body><div>
<p class="title-article-norm">Article premier</p><p class="norm">L'accord.</p>
<p class="norm">PROTOCOLE SUR X</p><div class="preamble"><p class="norm">L'Union,</p></div>
<p class="title-article-norm">Article 1</p><p class="stitle-article-norm">Objectifs</p><p class="norm">Le protocole.</p>
<p class="norm">ANNEXE 1</p><p class="norm">ACTES VISÉS</p><p class="norm">— Directive 2006/112/CE</p>
<p class="norm">PROTOCOLE SUR Y</p><p class="title-article-norm">Article 1</p><p class="norm">Autre.</p>
</div></body></html>"""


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

    def test_protocol_of_the_act_as_published_and_consolidated(self):
        write_tree(self.tmp, {"oj.xhtml": OJ, "flat.xhtml": FLAT})
        for name in ("oj.xhtml", "flat.xhtml"):
            items = {relp: (head, body) for relp, head, _, body in eu.parse(os.path.join(self.tmp, name), "PROTOCOLE SUR X")}
            self.assertEqual(items, {"article_1.md": ("Article 1, Objectifs", "Le protocole."),
                                     "annexe_1.md": ("Annexe 1", "ACTES VISÉS\n\n— Directive 2006/112/CE")}, name)

    def test_the_act_keeps_its_own_article_of_a_number(self):
        write_tree(self.tmp, {"oj.xhtml": OJ})
        items = eu.parse(os.path.join(self.tmp, "oj.xhtml"))
        # (Its annexes are those of its first consolidated version: articles() drops the protocol's.)
        self.assertEqual([(relp, body) for relp, _, _, body in items if "article_" in relp],
                         [("partie_i/article_1.md", "L'accord.")])


if __name__ == "__main__":
    unittest.main()
