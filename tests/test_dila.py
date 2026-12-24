"""sources/legi/textes.py: the deletions a daily archive lists reach the uncodified texts."""

import importlib.util
import os
import tempfile
import unittest

from helpers import write_tree

LEGI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sources", "legi")
TEXT = "JORF/TEXT/00/00/55/14/39/JORFTEXT000055143987"
OLD = f"legi/global/code_et_TNC_non_vigueur/TNC_non_vigueur/{TEXT}"
NEW = f"legi/global/code_et_TNC_en_vigueur/TNC_en_vigueur/{TEXT}"


def load_textes(root):
    os.environ["LEGI_ROOT"] = root
    spec = importlib.util.spec_from_file_location("dila_textes", os.path.join(LEGI, "textes.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DeleteListed(unittest.TestCase):
    def setUp(self):
        self._root = tempfile.TemporaryDirectory()
        self.root = self._root.name
        self._env = os.environ.get("LEGI_ROOT")
        self.textes = load_textes(self.root)

    def tearDown(self):
        if self._env is None:
            os.environ.pop("LEGI_ROOT", None)
        else:
            os.environ["LEGI_ROOT"] = self._env
        self._root.cleanup()

    def test_a_text_moved_into_force_keeps_only_its_new_place(self):
        t = os.path.join(self.root, "textes")
        write_tree(t, {f"{OLD}/texte/version/LEGITEXT000055145957.xml": "<old/>",
                       f"{NEW}/texte/version/LEGITEXT000055145957.xml": "<new/>"})
        with tempfile.TemporaryDirectory() as tmp:
            write_tree(tmp, {"20261130-213442/liste_suppression_legi_dossier.dat": f"{OLD} D\n"})
            self.textes.delete_listed(tmp)
        self.assertFalse(os.path.exists(os.path.join(t, OLD)))
        self.assertTrue(os.path.exists(os.path.join(t, NEW, "texte/version/LEGITEXT000055145957.xml")))

    def test_codes_and_odd_paths_are_left_alone(self):
        t = os.path.join(self.root, "textes")
        code = "legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/06/97/LEGITEXT000006069577"
        write_tree(t, {f"{code}/x.xml": "", f"{NEW}/x.xml": ""})
        with tempfile.TemporaryDirectory() as tmp:
            write_tree(tmp, {"liste_suppression_legi.dat": f"{code}\nlegi/global/code_et_TNC_en_vigueur/TNC_en_vigueur/../../x\n"})
            self.textes.delete_listed(tmp)
        self.assertTrue(os.path.exists(os.path.join(t, code, "x.xml")))
        self.assertTrue(os.path.exists(os.path.join(t, NEW, "x.xml")))


if __name__ == "__main__":
    unittest.main()
