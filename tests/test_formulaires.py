import os
import unittest
from unittest import mock

from helpers import TempDir, write_tree

import formulaires as F
from lib.pdflines import Line


def line(page, top, x0, x1, text, bold=False, cls="N", size=10.0, bottom=None):
    return Line(page, cls, bold, size, x0, top, x1, top + 10 if bottom is None else bottom, text)


# A part of a CA3 as anc_lines.swift gives it: a line number set apart from its
# label, its 4-digit code at the end of the row, a dotted field, then rows below.
FORM = [line(1, 100, 50, 70, "08"), line(1, 100.5, 80, 300, "Taux normal 20 %"), line(1, 100, 400, 430, "0207"),
        line(1, 101, 450, 500, "……"), line(1, 120, 50, 300, "Ventes"), line(2, 10, 50, 60, "A1"), line(2, 10, 200, 300, "B2")]


class LinesTest(unittest.TestCase):
    def test_form_rows(self):
        self.assertEqual(F.form_rows(FORM), "08 Taux normal 20 % | 0207\n\nVentes\n\nA1 | B2")

    def test_between(self):
        self.assertEqual([ln.text for ln in F.between(FORM, "08", "Ventes", "t")], ["08", "Taux normal 20 %", "0207", "……"])
        self.assertEqual(len(F.between(FORM, "Ventes", None, "t")), 3)
        for start, end in [("absent", None), ("08", "absent"), ("Ventes", "08")]:
            with self.subTest(start=start, end=end), self.assertRaises(SystemExit):
                F.between(FORM, start, end, "t")
        with self.assertRaises(SystemExit):
            F.between(FORM + [line(3, 1, 1, 2, "08")], "08", None, "twice")

    def test_pages(self):
        self.assertEqual(F.pages(FORM), "pages 1 à 2")
        self.assertEqual(F.pages(FORM[:2]), "page 1")
        self.assertEqual([ln.text for ln in F.on_pages(FORM, (2, 2))], ["A1", "B2"])

    def test_unrotate_joins_the_words_of_a_sideways_page(self):
        # Page 2 printed sideways: one line per word, bottom to top along x = 100;
        # a wide gap starts another cell.
        words = [line(2, 300, 100, 108, "Montant", bottom=320), line(2, 276, 100, 108, "total", bottom=296),
                 line(2, 100, 100, 108, "12", bottom=110)]
        out = F.unrotate([FORM[0]] + words, {2})
        self.assertEqual(out[0], FORM[0])
        self.assertEqual([(ln.page, ln.text, ln.x0, ln.top) for ln in out[1:]], [(2, "Montant total", 680, 100), (2, "12", 890, 100)])
        self.assertIs(F.unrotate(FORM, ()), FORM)

    def test_notice_text(self):
        notice = [line(1, 10, 50, 300, "Ligne 08", bold=True), line(1, 21, 50, 520, "Portez le montant des ventes."),
                  line(1, 40, 500, 520, "1/4")]
        self.assertEqual(F.notice_text(notice, 520), "**Ligne 08**\n\nPortez le montant des ventes.")


class BoxesTest(unittest.TestCase):
    def test_line_codes_hide_their_secondary_code(self):
        self.assertEqual(F.form_boxes(F.form_rows(FORM), {}, F.SECONDARY["default"]), ["08", "A1", "B2"])

    def test_what_is_not_a_box(self):
        rows = "A1 Ventes | 2024 | DE\n(II) | FA | 2TS AZ\n40 000 000 | 209 215\nI-A01 | VI\nFA"
        # Years, French words and Roman numerals (STOP), totals in parentheses,
        # amounts and boxes already seen are left out.
        self.assertEqual(F.form_boxes(rows, {}, F.SECONDARY["default"]), ["A1", "FA", "AZ", "209", "215", "I-A01"])

    def test_own_rules(self):
        conf, secondary = F._box_conf("dgfip/2039_sd/2026", "cadre_a")
        self.assertEqual(F.form_boxes("Bénéfice | 1\nPerte | 12\n2024", conf, secondary), ["1", "12"])
        conf, _ = F._box_conf("dgfip/2050_liasse/2026", "2059_a")
        self.assertEqual(F.form_boxes("anything", conf, None), [str(n) for n in range(13, 21)])
        self.assertEqual(F._box_conf("dgfip/2572_sd/2026", "x")[1].pattern, r"^\d{2}$")
        self.assertEqual(F._box_conf("dgfip/3310_ca3_sd/2026", "x"), ({}, F.SECONDARY["default"]))


class CoverageTest(unittest.TestCase):
    CODE = "\n".join(["## Cadre B", "```catala", "# Cases FS, FT et FU.", "# lignes 08 à 5B", "champ d'application X:",
                      "  définition ligne_fa égal à 1", "  définition case_0207 égal à 2", "  -- Ligne316",
                      "  # article 12 du CGI, 20 %", "```", "### Tests", "```catala", "  définition ligne_zz égal à 1", "```", ""])

    def test_code_of_stops_at_the_tests(self):
        code = F._code_of(self.CODE)
        self.assertIn("ligne_fa", code)
        self.assertNotIn("ligne_zz", code)
        self.assertNotIn("## Cadre B", code)

    def test_covered_boxes(self):
        boxes = ["FA", "0207", "316", "FS", "FT", "FU", "08", "09", "5B", "5C", "12", "20", "ZZ"]
        # Identifiers, comments and a range are covered; an article number, a rate
        # and the boxes of the tests are not.
        self.assertEqual(F.covered_boxes(F._code_of(self.CODE), boxes),
                         {"FA", "0207", "316", "FS", "FT", "FU", "08", "09", "5B"})

    def test_boxes_named_by_their_label(self):
        code = "# Montant des dons et date de versement\n# nom de l\u2019intermédiaire"
        boxes = ["montant des dons", "date de versement", "nom de l'intermédiaire", "adresse de l'intermédiaire", "nom"]
        # The longest labels first: "nom" inside "nom de l'intermédiaire" does not count.
        self.assertEqual(F.covered_boxes(code, boxes), {"montant des dons", "date de versement", "nom de l'intermédiaire"})


class ExistingTest(TempDir, unittest.TestCase):
    def test_coverage_is_not_a_file_of_sync(self):
        # sync removes the .md files it does not write: COVERAGE.md (written by
        # coverage) must not be one of them.
        forms = write_tree(os.path.join(self.tmp, "formulaires"),
                           {"README.md": "", "COVERAGE.md": "", "dgfip/x/2026/article_a.md": ""})
        with mock.patch.object(F, "FORMS", forms), mock.patch.object(F, "COVERAGE_MD", os.path.join(forms, "COVERAGE.md")):
            self.assertEqual(sorted(os.path.relpath(p, forms) for p in F.existing()), ["README.md", "dgfip/x/2026/article_a.md"])


class SourcesTest(unittest.TestCase):
    def test_millesimes_differ_only_where_said(self):
        older = F._millesime("dgfip/3310_ca3_sd/2026", dir="dgfip/3310_ca3_sd/2099", year=2099)
        newer = next(s for s in F.SOURCES if s["dir"] == "dgfip/3310_ca3_sd/2026")
        self.assertEqual((older["dir"], older["year"]), ("dgfip/3310_ca3_sd/2099", 2099))
        self.assertEqual(older["parts"], newer["parts"])
        self.assertEqual(newer["year"], 2026)

    def test_every_source_has_its_folder_once(self):
        dirs = [s["dir"] for s in F.SOURCES]
        self.assertEqual(len(dirs), len(set(dirs)))
        for s in F.SOURCES:
            with self.subTest(dir=s["dir"]):
                nums = [p["num"] for p in s["parts"]]
                self.assertEqual(len(nums), len(set(nums)))


if __name__ == "__main__":
    unittest.main()
