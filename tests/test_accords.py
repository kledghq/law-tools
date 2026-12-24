import os
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

from helpers import TempDir, fixture, write_tree

import accords

SOURCE = {"kind": "kali", "folder": "ani_2013", "title": "Accord national interprofessionnel du 11 janvier 2013",
          "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000027546648", "module": "Ani2013"}


class HeadingTest(unittest.TestCase):
    def test_heading(self):
        self.assertEqual(accords.heading({"debut": "2020-01-01", "fin": accords.OPEN_END, "id": "KALIARTI000027546652"}),
                         "### Version à compter du 2020-01-01 | KALIARTI000027546652")
        self.assertEqual(accords.heading({"debut": "2020-01-01", "fin": "2021-01-01", "id": "unedic_2019_article_1"}),
                         "### Version du 2020-01-01 au 2021-01-01 | unedic_2019_article_1")

    def test_heading_regex_takes_any_id(self):
        for v in [{"debut": "2020-01-01", "fin": accords.OPEN_END, "id": "KALIARTI000027546652"},
                  {"debut": "2020-01-01", "fin": "2021-01-01", "id": "ags_2024_taux"}]:
            m = accords.HEADING.match(accords.heading(v))
            start, end, open_start, vid = m.groups()
            self.assertEqual((start or open_start, end or accords.OPEN_END, vid), (v["debut"], v["fin"], v["id"]))


class TextOfTest(unittest.TestCase):
    def test_paragraphs_of_a_content_block(self):
        el = ET.fromstring("<CONTENU><p>Premier &amp; alinéa<br/>suite</p><p>Second</p>"
                           "<table><tr><td>a</td></tr></table><p/><p/><p/><p>Fin</p></CONTENU>")
        self.assertEqual(accords.text_of(el), "Premier & alinéa\nsuite\nSecond\na\n\nFin")
        self.assertEqual(accords.text_of(None), "")

    def test_xml_file_needs_an_article_id(self):
        with self.assertRaises(SystemExit):
            accords.xml_file("kali", "KALITEXT")


class SectionsTest(unittest.TestCase):
    def test_source_lines_are_not_quotes(self):
        out = accords.sections(fixture("accords_article.catala_fr"))
        (m, paras), (bad, none) = out
        self.assertEqual(m.group(4), "KALIARTI000027546652")
        self.assertEqual(paras, ["Les entreprises couvrent leurs salariés."])
        self.assertEqual((bad, none), ("### Version mal formée | KALIARTI000027546653", None))


class DocBodyTest(TempDir, unittest.TestCase):
    def test_lines_between_start_and_end_as_paragraphs(self):
        write_tree(self.tmp, {"text/unedic.txt": "\n".join([
            "=== page 1", "Préambule", "Article 1 - Taux", "La contribution est fixée",
            "à 4,05 % ;", "", "=== page 2", "Unédic - page 2", "les salaires sont retenus", "dans la limite :",
            "- de quatre plafonds", "Article 2 - Durée", "Hors du texte."])})
        v = {"id": "unedic_article_1", "file": "unedic", "start": r"^Article 1\b", "end": r"^Article 2\b",
             "skip": [r"^Unédic - page \d+$"]}
        with mock.patch.object(accords, "DOCS", self.tmp):
            body = accords.doc_body(v)
        self.assertEqual(body.split("\n\n"), [
            "Article 1 - Taux La contribution est fixée à 4,05 % ;",
            "les salaires sont retenus dans la limite :",
            "- de quatre plafonds"])

    def test_missing_start(self):
        write_tree(self.tmp, {"text/unedic.txt": "Rien\n"})
        with mock.patch.object(accords, "DOCS", self.tmp), self.assertRaises(SystemExit):
            accords.doc_body({"id": "x", "file": "unedic", "start": "^Article 9", "end": "^Fin"})

    def test_missing_text(self):
        with mock.patch.object(accords, "DOCS", self.tmp), self.assertRaises(SystemExit):
            accords.doc_lines("absent")


class LayoutTest(unittest.TestCase):
    def article(self):
        return {"source": SOURCE, "num": "1 bis", "path": "Titre Ier : Dispositions\n générales > Chapitre 2 : Santé",
                "versions": [{"id": "KALIARTI000000000001", "debut": "2013-06-14", "fin": "2016-01-01", "body": "Ancien  texte."},
                             {"id": "KALIARTI000000000002", "debut": "2016-01-01", "fin": accords.OPEN_END,
                              "url": "https://example.org/v2", "body": "Nouveau texte.\nSecond alinéa."}],
                "confirmed": []}

    def test_place(self):
        d, f = accords.place(self.article(), ".md")
        self.assertEqual(os.path.relpath(d, accords.ACCORDS), "ani_2013/titre_1/chapitre_2")
        self.assertEqual(f, "article_1_bis.md")

    def test_article_content(self):
        self.assertEqual(accords.article_content(self.article()), "\n".join([
            "## Accord national interprofessionnel du 11 janvier 2013, article 1 bis", "",
            "_Titre Ier : Dispositions générales ; Chapitre 2 : Santé_", "",
            "Source : https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000027546648", "",
            "### Version du 2013-06-14 au 2016-01-01 | KALIARTI000000000001", "", "Ancien texte.", "",
            "### Version à compter du 2016-01-01 | KALIARTI000000000002", "", "Source : https://example.org/v2", "",
            "Nouveau texte.", "", "Second alinéa.", ""]))

    def test_confirmed_decisions_follow_the_versions(self):
        a = dict(self.article(), path="", confirmed=[{"id": "ags_2024", "url": "https://example.org/ags", "body": "Taux maintenu."}])
        text = accords.article_content(a)
        self.assertNotIn("\n_", text)
        self.assertTrue(text.endswith("### Décision confirmant le taux | ags_2024\n\nSource : https://example.org/ags\n\nTaux maintenu.\n"))


if __name__ == "__main__":
    unittest.main()
