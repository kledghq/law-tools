import os
import unittest

from helpers import SCRIPTS, TempDir, fixture, write_tree

from lib import markdown
from lib.files import differs, files_under, module_of, out_of_sync, remove_empty_dirs, write_changed
from lib.paths import ROOT, TOOLS, rel
from lib.pdflines import Line, read_tsv
from lib.summary import PLACEHOLDER, placeholder_errors
from lib.text import ascii_slug, fill, natural, norm


class TextTest(unittest.TestCase):
    def test_ascii_slug(self):
        self.assertEqual(ascii_slug("Article 39 C bis"), "article_39_c_bis")
        self.assertEqual(ascii_slug("Code général des impôts, annexe IV"), "code_general_des_impots_annexe_iv")
        self.assertEqual(ascii_slug("L. 136-8"), "l_136_8")
        self.assertEqual(ascii_slug("  --Œuvre d'État--  "), "uvre_d_etat")
        self.assertEqual(ascii_slug(""), "")

    def test_natural_orders_numbers_by_value(self):
        nums = ["10", "9", "2 bis", "100", "2", "L. 10", "L. 9"]
        self.assertEqual(sorted(nums, key=natural), ["2", "2 bis", "9", "10", "100", "L. 9", "L. 10"])

    def test_norm(self):
        self.assertEqual(norm("l\u2019article\u00a0premier\u202f:  le\n\ttexte "), "l'article premier : le texte")

    def test_fill_wraps_each_paragraph(self):
        body = "  Premier   paragraphe.\t\n\n\n" + "mot " * 30 + "\n"
        out = fill(body)
        paras = out.split("\n\n")
        self.assertEqual(paras[0], "Premier paragraphe.")
        self.assertTrue(all(len(line) <= 78 for line in paras[1].split("\n")))
        self.assertEqual(paras[1].replace("\n", " "), ("mot " * 30).strip())

    def test_fill_keeps_long_words_and_hyphens(self):
        word = "https://www.legifrance.gouv.fr/" + "x" * 80
        self.assertEqual(fill(word), word)
        self.assertNotIn("\n", fill("taxe-" * 15)[:78])

    def test_fill_empty(self):
        self.assertEqual(fill(None), "")
        self.assertEqual(fill(" \n \n"), "")


class FilesTest(TempDir, unittest.TestCase):
    def test_files_under_sorted_by_extension(self):
        write_tree(self.tmp, {"b/x.md": "", "a/y.md": "", "a/z.catala_fr": "", "c.md": "", "a/README.txt": ""})
        self.assertEqual([os.path.relpath(p, self.tmp) for p in files_under(self.tmp, ".md")], ["a/y.md", "b/x.md", "c.md"])
        self.assertEqual(files_under(os.path.join(self.tmp, "missing"), ".md"), [])

    def test_write_changed_writes_only_what_differs(self):
        a, b = os.path.join(self.tmp, "d", "a.md"), os.path.join(self.tmp, "b.md")
        self.assertTrue(differs(a, "x"))
        self.assertEqual(write_changed({a: "é\n", b: "b\n"}), 2)
        self.assertFalse(differs(a, "é\n"))
        self.assertEqual(write_changed({a: "é\n", b: "b\n"}), 0)
        self.assertEqual(write_changed({a: "é\n", b: "changed\n"}), 1)
        with open(b, encoding="utf-8") as h:
            self.assertEqual(h.read(), "changed\n")

    def test_out_of_sync(self):
        write_tree(self.tmp, {"same.md": "s", "other.md": "o", "z_extra.md": "", "a_extra.md": ""})
        p = lambda n: os.path.join(self.tmp, n)
        want = {p("same.md"): "s", p("other.md"): "new", p("missing.md"): "m"}
        have = files_under(self.tmp, ".md")
        self.assertEqual(out_of_sync(want, have), [p("other.md"), p("missing.md"), p("a_extra.md"), p("z_extra.md")])

    def test_remove_empty_dirs(self):
        write_tree(self.tmp, {"keep/a.md": ""})
        os.makedirs(os.path.join(self.tmp, "empty", "deeper", "deepest"))
        remove_empty_dirs(self.tmp)
        self.assertEqual(sorted(os.listdir(self.tmp)), ["keep"])

    def test_module_of(self):
        self.assertEqual(module_of(fixture("law_article.catala_fr")), "Cgi_287")
        write_tree(self.tmp, {"x.catala_fr": "## No module\n"})
        self.assertIsNone(module_of(os.path.join(self.tmp, "x.catala_fr")))


class SummaryTest(TempDir, unittest.TestCase):
    def test_placeholder_errors(self):
        write_tree(self.tmp, {
            "todo.catala_fr": "> Module A_1\n\n" + PLACEHOLDER + " Versions tenues.\n",
            "old.catala_fr": "> Module A_2\n\n**What this article computes.** Le champ X donne Y.\n",
            "part.catala_fr": "> Module A_3\n\n**What this part computes.** Le champ X donne Y.\n",
            "done.catala_fr": "> Module A_4\n\n**Taux de la taxe.** Le champ Taux donne le taux.\n",
        })
        paths = sorted(os.path.join(self.tmp, n) for n in os.listdir(self.tmp))
        errors = placeholder_errors(paths)
        self.assertEqual([e.split(": ")[0].rsplit(os.sep, 1)[-1] for e in errors],
                         ["old.catala_fr:3", "part.catala_fr:3", "todo.catala_fr:3"])
        self.assertTrue(all("placeholder summary left" in e for e in errors))

    def test_placeholder_is_a_bold_todo(self):
        self.assertTrue(PLACEHOLDER.startswith("**TODO") and PLACEHOLDER.endswith(".**"))


class PathsTest(unittest.TestCase):
    def test_tools_and_law(self):
        self.assertEqual(os.path.join(TOOLS, "sync"), SCRIPTS)
        self.assertTrue(os.path.exists(os.path.join(TOOLS, "sync", "law.py")))
        self.assertEqual(rel(os.path.join(ROOT, "codes", "README.md")), os.path.join("codes", "README.md"))

    def test_law_repo_from_the_environment(self):
        import importlib

        import lib.paths as paths
        old = os.environ.get("LAW_REPO")
        try:
            os.environ["LAW_REPO"] = "/somewhere/law"
            self.assertEqual(importlib.reload(paths).ROOT, "/somewhere/law")
        finally:
            if old is None:
                os.environ.pop("LAW_REPO", None)
            else:
                os.environ["LAW_REPO"] = old
            importlib.reload(paths)


class MarkdownTest(unittest.TestCase):
    def test_table(self):
        self.assertEqual(markdown.table([["A", "B"], ["1", "2"], ["3", ""]]),
                         "| A | B |\n|---|---|\n| 1 | 2 |\n| 3 |  |")

    def test_table_in_a_quote(self):
        self.assertEqual(markdown.table([["Taux"], ["20 %"]], "> "), "> | Taux |\n> |---|\n> | 20 % |")


class PdfLinesTest(unittest.TestCase):
    def test_read_tsv(self):
        lines = read_tsv(fixture("lines.tsv"))
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], Line(1, "N", False, 10.0, 56.7, 100.5, 300.0, 110.5, "Article premier"))
        # Non-breaking spaces become spaces; the text is stripped.
        self.assertEqual(lines[1].text, "Commentaire de l ANC")
        self.assertTrue(lines[1].bold)
        self.assertEqual((lines[2].page, lines[2].cls, lines[2].size), (2, "G", 8.0))

    def test_old_file_without_positions(self):
        with self.assertRaises(SystemExit) as e:
            read_tsv(fixture("lines_old.tsv"))
        self.assertIn("older law-tools/sync/anc_lines.sh", str(e.exception))


if __name__ == "__main__":
    unittest.main()
