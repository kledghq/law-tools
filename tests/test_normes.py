import os
import unittest

from helpers import TempDir, write_tree

import normes as N
from lib.pdflines import Line


def line(page, top, x0, x1, text, bold=False, cls="N", size=10.0):
    return Line(page, cls, bold, size, x0, top, x1, top + 10, text)


# A list item set apart from its marker, a paragraph over two lines, a word cut
# by a hyphen, a table of two rows, then a paragraph.
LINES = [line(1, 100, 50, 55, "•"), line(1, 100, 70, 520, "Les actifs sont comptabilisés au coût"),
         line(1, 111, 50, 300, "d'acquisition."), line(1, 122, 50, 520, "Le second paragraphe com-"),
         line(1, 133, 50, 200, "mence ici."), line(1, 150, 50, 100, "Compte"), line(1, 150, 300, 400, "Montant"),
         line(1, 161, 50, 100, "101"), line(1, 161, 350, 400, "12 | 3"), line(1, 175, 50, 520, "Fin du texte.")]


class HeadingsTest(unittest.TestCase):
    def test_article_num(self):
        self.assertEqual(N.article_num("214 - 13"), "214-13")
        self.assertEqual(N.article_num("1121 -1  bis"), "1121-1 bis")

    def test_heading_folder_and_label(self):
        cases = [("TITRE I – OBJET ET PRINCIPES", "titre_1", "Titre I : OBJET ET PRINCIPES"),
                 ("Chapitre premier - Dispositions", "chapitre_1", "Chapitre premier : Dispositions"),
                 ("Section 2 bis", "section_2_bis", "Section 2 bis"),
                 ("Annexe", "annexe", "Annexe")]
        for label, folder, clean in cases:
            with self.subTest(label=label):
                self.assertEqual(N.heading_folder(label), folder)
                self.assertEqual(N.clean_heading(label), clean)

    def test_article_patterns(self):
        self.assertEqual(N.ARTICLE.match("Article 214-13 Les actifs").groups(), ("214-13", "Les actifs"))
        self.assertEqual(N.PLAIN_ARTICLE.match("Article 1er - Objet").groups(), ("1", "Objet"))
        self.assertIsNone(N.ARTICLE.match("Article 3"))

    def test_module_prefix(self):
        anc = os.path.join(N.NORMES, "anc")
        self.assertEqual(N.module_prefix(os.path.join(anc, "reglement_2014_03", "x", "article_1.md")), "Pcg")
        self.assertEqual(N.module_prefix(os.path.join(anc, "reglement_2014_03_2019", "article_1.md")), "Pcg2019")
        self.assertEqual(N.module_prefix(os.path.join(anc, "reglement_2014_07", "article_1.md")), "Anc201407")
        self.assertEqual(N.module_prefix(os.path.join(anc, "recueil_2023_banques", "article_1.md")), "Anc2023banques")


class LayoutTest(unittest.TestCase):
    def test_rows_join_a_lone_marker_to_its_text(self):
        self.assertEqual([[c.text for c in r] for r in N.rows(LINES)][:2],
                         [["• Les actifs sont comptabilisés au coût"], ["d'acquisition."]])

    def test_blocks_and_wrap(self):
        self.assertEqual(N.wrap(N.blocks(LINES, 520)), "\n\n".join([
            "• Les actifs sont comptabilisés au coût d'acquisition.",
            "Le second paragraphe com-mence ici.",
            "| Compte | Montant |\n|---|---|\n| 101 | 12 \\| 3 |",
            "Fin du texte."]))

    def test_new_paragraph(self):
        prev = line(1, 100, 50, 520, "une phrase qui continue")
        self.assertFalse(N.new_paragraph(prev, line(1, 111, 50, 520, "sur la ligne suivante"), 520))
        self.assertTrue(N.new_paragraph(prev, line(1, 140, 50, 520, "après un blanc"), 520))
        self.assertTrue(N.new_paragraph(line(1, 100, 50, 520, "Fin."), line(1, 111, 50, 520, "Début"), 520))
        self.assertTrue(N.new_paragraph(line(1, 100, 50, 200, "Un titre"), line(1, 111, 50, 520, "Le texte"), 520))
        self.assertTrue(N.new_paragraph(prev, line(1, 111, 50, 520, "401 Fournisseurs"), 520))

    def test_right_margin(self):
        full = [line(1, i, 50, 519.6, "x" * 50) for i in range(3)] + [line(1, 9, 50, 300, "y" * 50)]
        self.assertEqual(N.right_margin(full), 520)
        self.assertEqual(N.right_margin([]), 520)

    def test_doctrine_titles_in_bold(self):
        lines = [line(1, 1, 50, 300, "IR 3 -", bold=True), line(1, 12, 50, 300, "Titre suite", bold=True),
                 line(1, 23, 50, 520, "Le texte.")]
        self.assertEqual(N.doctrine_text(lines, 520), "**IR 3 - Titre suite**\n\nLe texte.")


class QuotesTest(TempDir, unittest.TestCase):
    def test_unquoted(self):
        p = os.path.join(write_tree(self.tmp, {"a.catala_fr": "> Module X\n\nLes actifs sont\ncomptabilisés.\n\n```catala\nLe passif.\n```\n"}),
                         "a.catala_fr")
        self.assertEqual(N.unquoted(p, "Les actifs sont comptabilisés.\n\nLe passif."), ["Le passif."])

    def test_words(self):
        self.assertEqual(N.words("Les « actifs », 12 \\| %"), ["Les", "actifs", "12"])


class SourcesTest(unittest.TestCase):
    def test_regulations_from_data(self):
        # data/anc_reglements.json is read with the sources written in normes.py.
        folders = [s["folder"] for s in N.SOURCES]
        self.assertEqual(len(folders), len(set(folders)))
        self.assertGreater(len(N.SOURCES), 10)


if __name__ == "__main__":
    unittest.main()
