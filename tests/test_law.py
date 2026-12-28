import os
import sqlite3
import unittest
from unittest import mock

from helpers import TempDir, fixture

import law


def legi(rows, codes=()):
    """An in-memory LEGI database: art(id, code, num, debut, fin, path, body), and code(alias, title)."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE art (id, code, num, debut, fin, path, body)")
    db.executemany("INSERT INTO art VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    if codes:
        db.execute("CREATE TABLE code (alias, title)")
        db.executemany("INSERT INTO code VALUES (?, ?)", codes)
    return db


PATH = "Livre premier : Assiette et liquidation de l'impôt > Titre II : Taxes sur le chiffre d'affaires"
ROWS = [
    ("LEGIARTI000000000001", "CGI", "287", "2010-01-01", "2015-01-01", PATH, "Premier texte."),
    # Stillborn: ends the day it starts.
    ("LEGIARTI000000000002", "CGI", "287", "2015-01-01", "2015-01-01", PATH, "Mort-né."),
    ("LEGIARTI000000000003", "CGI", "287", "2015-01-01", law.OPEN_END, PATH, "Second  texte.\n\nAlinéa."),
    ("LEGIARTI000000000004", "CGI", "10", "2000-01-01", law.OPEN_END, "Livre premier : Assiette > Chapitre premier : Impôt sur le revenu", "Dix."),
    ("LEGIARTI000000000005", "CGI", "9", "2000-01-01", law.OPEN_END, "Livre premier : Assiette > Chapitre premier : Impôt sur le revenu", "Neuf."),
    ("LEGIARTI000000000006", "CGI", "1", "2000-01-01", "2005-01-01", "Livre premier : Assiette", "Abrogé."),
]


class NamesTest(unittest.TestCase):
    def test_folder_name(self):
        cases = {
            "Section VII : Obligations des redevables": "section_7",
            "I : Obligations générales": "i",
            "Première Partie : Impôts d'État": "partie_1",
            "PARTIE LÉGISLATIVE": "partie_legislative",
            "Chapitre premier : Impôt sur le revenu": "chapitre_1",
            "Section II bis : Taxe": "section_2_bis",
            "Livre Ier : Assiette": "livre_1",
            "Titre IV : Enregistrement": "titre_4",
            "Sous-section 2 : Champ": "sous_section_2",
            "Annexe 1": "annexe_1",
            "C bis": "c_bis",
            "8-0 quinquies : Régimes": "8_0_quinquies",
            "3° Prescriptions": "3",
            "Dispositions communes aux impôts et taxes de toute nature": "dispositions_communes_aux_impots_et_taxes",
        }
        for label, folder in cases.items():
            with self.subTest(label=label):
                self.assertEqual(law.folder_name(label), folder)

    def test_roman_and_number(self):
        self.assertEqual(law.roman("xiv"), 14)
        self.assertEqual(law.roman("xl"), 40)
        self.assertIsNone(law.roman("mix"))
        self.assertEqual(law.number("Ier"), "1")
        self.assertEqual(law.number("première"), "1")
        self.assertEqual(law.number("12."), "12")
        self.assertEqual(law.number("iv"), "4")
        self.assertEqual(law.number("bis"), "bis")

    def test_article_names(self):
        self.assertEqual(law.article_file("L. 16 B"), "article_l_16_b.md")
        self.assertEqual(law.article_file("287", ".catala_fr"), "article_287.catala_fr")
        self.assertEqual(law.module_name("CGI", "39 C"), "Cgi_39_c")
        self.assertEqual(law.module_name("CGIAN3", "50"), "Cgian3_50")

    def test_segments_drop_stray_breaks(self):
        self.assertEqual(law.segments("Partie\n législative > Livre  premier >  "), ["Partie législative", "Livre premier"])

    def test_place(self):
        d, f = law.place("CGI", PATH, "287")
        self.assertEqual(os.path.relpath(d, law.CODES), "code_general_des_impots/livre_1/titre_2")
        self.assertEqual(f, "article_287.md")


class HeadingTest(unittest.TestCase):
    def test_closed_and_open_versions(self):
        m = law.HEADING.match("### Version du 2020-01-01 au 2024-01-01 | LEGIARTI000041234567")
        self.assertEqual(m.groups(), ("2020-01-01", "2024-01-01", None, "LEGIARTI000041234567"))
        m = law.HEADING.match("### Version à compter du 2024-01-01 | JORFARTI000041234568")
        self.assertEqual(m.groups(), (None, None, "2024-01-01", "JORFARTI000041234568"))

    def test_rejects(self):
        for h in ["### Version du 2020-01-01 | LEGIARTI000041234567",
                  "### Version à compter du 2024-01-01 | KALIARTI000041234568",
                  "### Version à compter du 2024-01-01 | LEGIARTI0000412345",
                  "## Version à compter du 2024-01-01 | LEGIARTI000041234568"]:
            with self.subTest(h=h):
                self.assertIsNone(law.HEADING.match(h))


class SectionsTest(unittest.TestCase):
    def test_quoted_paragraphs_by_version(self):
        out = law.sections(fixture("law_article.catala_fr"))
        self.assertEqual(len(out), 3)
        (m1, p1), (m2, p2), (bad, none) = out
        self.assertEqual(m1.group(4), "LEGIARTI000041234567")
        # Code blocks, tables, notes in parentheses, "[...]" and quotes are skipped;
        # the lines of a paragraph are joined.
        self.assertEqual(p1, ["1. Tout redevable de la taxe sur la valeur ajoutée est tenu de déposer une déclaration.",
                              "2. Le second paragraphe."])
        self.assertEqual((m2.group(3), p2), ("2024-01-01", ["Le texte nouveau."]))
        # A malformed heading naming an article id is reported, its text not checked.
        self.assertEqual((bad, none), ("### Version mal formée | LEGIARTI000041234569", None))


class ArticleTest(unittest.TestCase):
    def rows(self):
        return [r[:1] + r[3:] for r in ROWS if r[2] == "287"]

    def test_article_content(self):
        self.assertEqual(law.article_content("CGI", "287", self.rows()), "\n".join([
            "## Code général des impôts, article 287", "",
            "_Livre premier : Assiette et liquidation de l'impôt ; Titre II : Taxes sur le chiffre d'affaires_", "",
            "### Version du 2010-01-01 au 2015-01-01 | LEGIARTI000000000001", "", "Premier texte.", "",
            "### Version du 2015-01-01 au 2015-01-01 | LEGIARTI000000000002", "", "Mort-né.", "",
            "### Version à compter du 2015-01-01 | LEGIARTI000000000003", "", "Second texte.", "", "Alinéa.", ""]))

    def test_module_skeleton_picks_the_versions_that_apply(self):
        s = law.module_skeleton("CGI", "287", self.rows())
        self.assertTrue(s.startswith("> Module Cgi_287\n"))
        # The stillborn version keeps its text but gets no constructor.
        self.assertIn("  -- AucunTexte\n  -- Cgi287_2010_01_01\n  -- Cgi287_2015_01_01\n\n", s)
        self.assertIn("### Version du 2015-01-01 au 2015-01-01 | LEGIARTI000000000002\n\nMort-né.", s)
        self.assertIn("  étiquette version_2\n  exception version_1\n"
                      "  définition texte sous condition date_appréciation >= |2015-01-01|\n"
                      "  conséquence égal à Cgi287_2015_01_01\n```", s)
        # The last version is open: no AucunTexte after it. The test asks the day before the first.
        self.assertNotIn("conséquence égal à AucunTexte", s)
        self.assertIn("date_appréciation: |2009-12-31|", s)

    def test_module_skeleton_leaves_a_summary_todo_that_check_catches(self):
        s = law.module_skeleton("CGI", "287", self.rows())
        self.assertIn("\n\n" + law.PLACEHOLDER + " Versions tenues : une section par\nversion ci-dessous. "
                      "Avant le 2010-01-01, pas de règle : TexteApplicable donne\nAucunTexte.\n", s)
        self.assertNotIn("What this article computes", s)
        with mock.patch("builtins.open", mock.mock_open(read_data=s)):
            self.assertEqual(len(law.placeholder_errors(["cgi_287.catala_fr"])), 1)

    def test_module_skeleton_of_a_repealed_article(self):
        rows = [("LEGIARTI000000000001", "2010-01-01", "2015-01-01", PATH, "Texte.")]
        s = law.module_skeleton("CGI", "287", rows)
        self.assertIn("  exception version_1\n  définition texte sous condition date_appréciation >= |2015-01-01|\n"
                      "  conséquence égal à AucunTexte", s)

    def test_same_day_versions_the_one_that_lasts_applies(self):
        rows = [("LEGIARTI000000000001", "2010-01-01", "2012-01-01", PATH, "Court."),
                ("LEGIARTI000000000002", "2010-01-01", law.OPEN_END, PATH, "Long.")]
        s = law.module_skeleton("CGI", "287", rows)
        self.assertEqual(s.count("  -- Cgi287_2010_01_01"), 1)
        self.assertNotIn("version_2", s)


class VersionsTest(unittest.TestCase):
    def setUp(self):
        self.db = legi(ROWS)
        self.addCleanup(self.db.close)

    def test_latest_from_a_day(self):
        ids = lambda rows: [r[0] for r in rows]
        self.assertEqual(ids(law.latest(self.db, "CGI", "287")), ["LEGIARTI000000000001", "LEGIARTI000000000002", "LEGIARTI000000000003"])
        # fin is exclusive: a version ending on the day is not in force that day.
        self.assertEqual(ids(law.latest(self.db, "CGI", "287", "2015-01-01")), ["LEGIARTI000000000003"])

    def test_in_force(self):
        self.assertEqual(len(law.in_force(self.db, "CGI", "287", "2020-06-01")), 1)
        with self.assertRaises(SystemExit) as e:
            law.in_force(self.db, "CGI", "1", "2020-06-01")
        self.assertEqual(str(e.exception), "CGI 1 is not in force (last version ended 2005-01-01)")
        with self.assertRaises(SystemExit) as e:
            law.in_force(self.db, "CGI", "2", "2020-06-01")
        self.assertEqual(str(e.exception), "CGI 2 is not in LEGI")


class LoadCodesTest(unittest.TestCase):
    def setUp(self):
        self.saved = dict(law.CODE_NAMES)

    def tearDown(self):
        law.CODE_NAMES.clear()
        law.CODE_NAMES.update(self.saved)

    def test_codes_and_uncodified_texts(self):
        db = legi([], codes=[("CGI", "Code général des impôts"),
                             ("TRAVAIL", "Code du travail"),
                             ("LOI_2019_1479", "LOI n° 2019-1479 du 28 décembre 2019 de finances pour 2020 (1)"),
                             ("DECRET_2020_1", "Décret n° 2020-1")])
        self.addCleanup(db.close)
        law.load_codes(db)
        self.assertEqual(law.CODE_NAMES["CGI"], self.saved["CGI"])
        self.assertEqual(law.CODE_NAMES["TRAVAIL"], ("code_du_travail", "Code du travail"))
        self.assertEqual(law.CODE_NAMES["LOI_2019_1479"],
                         ("textes_non_codifies/lois/loi_2019_1479", "LOI n° 2019-1479 du 28 décembre 2019 de finances pour 2020"))
        self.assertEqual(law.CODE_NAMES["DECRET_2020_1"][0], "textes_non_codifies/decrets/decret_2020_1")

    def test_folder_clash(self):
        db = legi([], codes=[("CGI_BIS", "Code général des impôts")])
        self.addCleanup(db.close)
        with self.assertRaises(SystemExit):
            law.load_codes(db)


class PlanTest(TempDir, unittest.TestCase):
    def test_plan_writes_articles_and_readmes(self):
        codes = os.path.join(self.tmp, "codes")
        db = legi(ROWS)
        self.addCleanup(db.close)
        with mock.patch.object(law, "CODES", codes), \
                mock.patch.object(law, "catala_articles", lambda normes=False: []), \
                mock.patch.object(law, "modules", lambda: {}):
            out = law.plan(db, "2020-06-01", ["CGI"])
        files = sorted(os.path.relpath(p, codes) for p in out)
        self.assertEqual(files, [
            "README.md",
            "code_general_des_impots/README.md",
            "code_general_des_impots/livre_1/README.md",
            "code_general_des_impots/livre_1/chapitre_1/README.md",
            "code_general_des_impots/livre_1/chapitre_1/article_10.md",
            "code_general_des_impots/livre_1/chapitre_1/article_9.md",
            "code_general_des_impots/livre_1/titre_2/README.md",
            "code_general_des_impots/livre_1/titre_2/article_287.md",
        ])
        # Only the version in force on the day or later; article 1, repealed, is left out.
        art = out[os.path.join(codes, "code_general_des_impots/livre_1/titre_2/article_287.md")]
        self.assertIn("LEGIARTI000000000003", art)
        self.assertNotIn("LEGIARTI000000000001", art)
        # Articles in natural order; subdivisions by their smallest article.
        chap = out[os.path.join(codes, "code_general_des_impots/livre_1/chapitre_1/README.md")]
        self.assertLess(chap.index("[Article 9]"), chap.index("[Article 10]"))
        livre = out[os.path.join(codes, "code_general_des_impots/livre_1/README.md")]
        self.assertLess(livre.index("(chapitre_1/README.md)"), livre.index("(titre_2/README.md)"))
        self.assertIn("3 articles. Written by `python3 -I law-tools/sync/law.py sync` from LEGI: do not edit.", livre)
        top = out[os.path.join(codes, "README.md")]
        self.assertIn("Articles in force on 2020-06-01 or later.", top)
        self.assertIn("- [Code général des impôts](code_general_des_impots/README.md): 3 articles", top)

    def test_annexes_number_their_own_articles(self):
        # Code de commerce: annexes 1-1 and 7-10 both have an "Annexe IV",
        # different texts; each gets its own file in its own annexe.
        a11 = "Partie Arrêtés > LIVRE Ier : Du commerce en général. > ANNEXE 1-1 (ANNEXE AUX ARTICLES A. 123-45, A. 134-2)"
        a710 = "Partie Arrêtés > LIVRE VII : Des juridictions commerciales. > ANNEXE 7-10 (ANNEXE AUX ARTICLES A. 762-2 À A. 762-4)"
        rows = [
            ("LEGIARTI000026249760", "CCOM", "Annexe IV", "2012-09-01", law.OPEN_END, a11, "Demande d'inscription modificative."),
            ("LEGIARTI000026592166", "CCOM", "Annexe IV", "2013-07-01", law.OPEN_END, a710, "Tableau des tribunaux."),
            ("LEGIARTI000046507885", "CCOM", "Annexe I", "2022-10-30", law.OPEN_END, a11, "Immatriculation."),
            ("LEGIARTI000026592187", "CCOM", "Annexe I", "2013-07-01", law.OPEN_END, a710, "Ressorts."),
        ]
        codes = os.path.join(self.tmp, "codes")
        db = legi(rows)
        self.addCleanup(db.close)
        with mock.patch.object(law, "CODES", codes), \
                mock.patch.object(law, "catala_articles", lambda normes=False: []), \
                mock.patch.object(law, "modules", lambda: {}):
            out = law.plan(db, "2026-12-28", ["CCOM"])
        one = os.path.join(codes, "code_de_commerce/partie_arretes/livre_1/annexe_1_1_annexe_aux_articles")
        seven = os.path.join(codes, "code_de_commerce/partie_arretes/livre_7/annexe_7_10_annexe_aux_articles")
        self.assertIn("LEGIARTI000026249760", out[os.path.join(one, "article_annexe_iv.md")])
        self.assertNotIn("LEGIARTI000026592166", out[os.path.join(one, "article_annexe_iv.md")])
        self.assertIn("LEGIARTI000026592166", out[os.path.join(seven, "article_annexe_iv.md")])
        self.assertNotIn("LEGIARTI000026249760", out[os.path.join(seven, "article_annexe_iv.md")])
        self.assertNotIn("LEGIARTI000026592187", out[os.path.join(one, "article_annexe_i.md")])
        self.assertIn("[Article Annexe IV](article_annexe_iv.md)", out[os.path.join(one, "README.md")])
        self.assertIn("4 articles", out[os.path.join(codes, "code_de_commerce/README.md")])


class AnnexeTest(unittest.TestCase):
    def test_annexe_of(self):
        self.assertEqual(law.annexe_of(PATH), "")
        self.assertEqual(law.annexe_of("Partie Arrêtés > LIVRE Ier : Du commerce en général. > ANNEXE 1-1 (ANNEXE AUX ARTICLES A. 123-45)"),
                         "partie_arretes/livre_1/annexe_1_1_annexe_aux_articles")
        # The innermost annexe, with the folders above it: two chapters' "Annexes" differ.
        self.assertEqual(law.annexe_of("Partie Arrêtés > LIVRE VIII : Professions. > Annexes partie A Livre VIII > ANNEXE 8-2 (ANNEXE À L'ARTICLE A. 814-1)"),
                         "partie_arretes/livre_8/annexes_partie_a_livre_viii/annexe_8_2_annexe_a_l")
        self.assertNotEqual(law.annexe_of("Partie réglementaire > Chapitre II : Locaux > Annexes"),
                            law.annexe_of("Partie réglementaire > Chapitre III : Autres > Annexes"))

    def test_one_article(self):
        a, b = "Livre Ier > ANNEXE 1-1 (x)", "Livre VII > ANNEXE 7-10 (y)"
        rows = [("LEGIARTI000000000001", "2012-09-01", law.OPEN_END, a, "A."),
                ("LEGIARTI000000000002", "2013-07-01", law.OPEN_END, b, "B.")]
        with self.assertRaises(SystemExit) as e:
            law.one_article("CCOM", "Annexe IV", rows)
        self.assertIn("name one with --annexe", str(e.exception))
        self.assertEqual(law.one_article("CCOM", "Annexe IV", rows, law.annexe_of(b)), rows[1:])
        self.assertEqual(law.one_article("CGI", "287", rows[:1]), rows[:1])


if __name__ == "__main__":
    unittest.main()
