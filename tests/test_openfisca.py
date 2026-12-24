import unittest

import helpers  # noqa: F401  (puts sync/ on sys.path)

import openfisca as o


class LiteralsTest(unittest.TestCase):
    def test_camel(self):
        self.assertEqual(o.camel("taux réduit"), "TauxReduit")
        self.assertEqual(o.camel("plafond_securite_sociale"), "PlafondSecuriteSociale")
        # A Catala name starts with a letter.
        self.assertEqual(o.camel("2023 plafond"), "P2023Plafond")

    def test_lit_dec(self):
        self.assertEqual(o.lit_dec(0.1), "0,1")
        self.assertEqual(o.lit_dec(3), "3,0")
        self.assertEqual(o.lit_dec("0.0575"), "0,0575")
        self.assertEqual(o.lit_dec(1e-07), "0,0000001")

    def test_lit_money(self):
        self.assertEqual(o.lit_money(1234.5), "1 234,50 €")
        self.assertEqual(o.lit_money(1000000.05), "1 000 000,05 €")
        self.assertEqual(o.lit_money(-3), "-3 €")
        self.assertEqual(o.lit_money(0.004), "0 €")

    def test_condition(self):
        self.assertEqual(o.condition("2020-01-01", None), "date_appréciation >= |2020-01-01|")
        self.assertEqual(o.condition("2020-01-01", "2021-01-01"),
                         "date_appréciation >= |2020-01-01| et date_appréciation < |2021-01-01|")


class PeriodsTest(unittest.TestCase):
    def test_from_since_nulls_ending(self):
        values = {"2000-01-01": {"value": 1}, "2010-01-01": {"value": 2}, "2015-01-01": {"value": None}, "2020-01-01": 3}
        self.assertEqual(o.periods(values), [(o.SINCE, "2010-01-01", 1), ("2010-01-01", "2015-01-01", 2), ("2020-01-01", None, 3)])

    def test_values_ended_before_since_are_left_out(self):
        self.assertEqual(o.periods({"1990-01-01": {"value": 1}, "2001-01-01": {"value": 2}}), [(o.SINCE, None, 2)])
        self.assertEqual(o.periods({}), [])


class ReferencesTest(unittest.TestCase):
    def test_link_drops_the_text_fragment(self):
        self.assertEqual(o.link("https://www.legifrance.gouv.fr/a b#:~:text=taux"), "https://www.legifrance.gouv.fr/a%20b")

    def test_by_date_from_the_one_in_force_on_since(self):
        meta = {"reference": {"1995-01-01": {"title": "trop ancien", "href": "x"},
                              "2000-01-01": "en vigueur en 2002",
                              "2010-01-01": [{"title": " Article 219 ", "href": "https://a b#:~:text=z"}, {"title": "Sans lien"}, None]}}
        self.assertEqual(o.references(meta), ["- 2000-01-01 : en vigueur en 2002",
                                              "- 2010-01-01 : [Article 219](https://a%20b)",
                                              "- 2010-01-01 : Sans lien"])

    def test_list_and_none(self):
        self.assertEqual(o.references({"reference": [{"title": "T"}, {"title": "U", "href": "h"}]}), ["- T", "- [U](h)"])
        self.assertEqual(o.references(None), [])
        self.assertEqual(o.references({}), [])

    def test_title_articles(self):
        meta = {"reference": {"2020-01-01": [
            {"title": "Article 219 du CGI"},
            {"title": "Art. L. 136-8 du code de la sécurité sociale"},
            {"title": "Article 231 bis du code général des impôts"},
            {"title": "Article 3 de la loi n° 2019-1479"},
            {"title": "Article L3121-1 du code du travail"}]}}
        self.assertEqual(o.title_articles(meta), {("CGI", "219"), ("SECURITE_SOCIALE", "L136-8"), ("CGI", "231 bis"),
                                                  ("TRAVAIL", "L3121-1")})
        self.assertEqual(o.title_articles({}), set())


class AmountsTest(unittest.TestCase):
    def test_number(self):
        self.assertEqual(o.number("1 234,5"), 1234.5)
        self.assertEqual(o.number("1.000"), 1000.0)
        self.assertEqual(o.number("1\u202f000\u00a0000"), 1000000.0)

    def test_amounts(self):
        pct, eur = o.amounts("au taux de 6,9 % et 6,8 points ; 9,2 pour cent ; 1 000 000 € ; "
                             "3 millions d'euros ; 2 milliards d’euros ; 42 euros")
        self.assertEqual(pct, {6.9, 6.8, 9.2})
        self.assertEqual(eur, {1e6, 3e6, 2e9, 42.0})

    def test_close_and_fmt(self):
        self.assertTrue(o.close(0.069, [0.0690000001, 1]))
        self.assertFalse(o.close(0.069, [0.07]))
        self.assertTrue(o.close(0, [1e-7]))
        self.assertEqual(o.fmt(1234.5), "1 234,5")
        self.assertEqual(o.fmt(0.25), "0,25")
        self.assertEqual(o.fmt(1e6), "1 000 000")

    def test_reviewed(self):
        self.assertTrue(o.reviewed("x.taxsal.taux_maj").startswith("Not a gap"))
        self.assertEqual(o.reviewed("x.taxsal.taux_maj.autre"), "")


if __name__ == "__main__":
    unittest.main()
