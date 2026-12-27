#!/usr/bin/env python3
"""Texts of social law outside the codes that law.py does not lay out, in
accords/, like the codes: one folder per heading, one file per article, the
text of every version.

  accords.py sync        write accords/ from the sources below
  accords.py check       check accords/ is what sync writes, and every article
                         in Catala against its source text
  accords.py implement accords/.../article_35.md
                         turn an article into an article in Catala
  accords.py text        extract the text of the downloaded documents
                         (raw/*.pdf with law-tools/sync/macos/pdf_text.swift, raw/*.html)

Three kinds of sources, all official:

- "kali": agreements of the social partners consolidated by the DILA in KALI
  (Légifrance, conventions collectives), read from the KALI dump
  (https://echanges.dila.gouv.fr/OPENDATA/KALI/, Freemium_kali_global_*.tar.gz)
  extracted to ~/legal-data/kali/x (or KALI_DIR): an interprofessional
  agreement (ANI) extended by arrêté, a convention d'assurance chômage agreed
  by arrêté, the clauses of a convention collective de branche. Versions and
  their dates are KALI's; headings name KALIARTI ids. A clause rewritten by
  the successive agreements of a branch (a salary grid) names its versions
  one by one: the article of each agreement, from the agreement's date of
  effect to the next one's (KALI keeps a replaced grid in force).
- "legi": articles of an annex of a décret, with their own numbering (a
  number repeats between the décret and its annexes, which law.py cannot
  place), read from the LEGI extract of the text by
  law-tools/sources/legi/textes.py extract (~/legal-data/legi/textes).
- "document": texts published only as files by the body that made them
  (Unédic, the board of the AGS), downloaded to ~/legal-data/accords/raw (or
  ACCORDS_DIR) and turned into text by `accords.py text`. Each version names
  the file, the lines it spans (from a start line to an end line, both
  regular expressions) and the dates in force the document gives; its id is
  the document's name and the article's number.

check, like law.py check: the .md files and READMEs are what sync writes;
each "### Version du A au B | ID" or "### Version à compter du A | ID"
heading names a version of the article with these dates; every paragraph
quoted under it (code blocks, tables, "[...]" and notes in parentheses
skipped) appears word for word in that version; no later version of the
article is left out. Module names are checked with the other articles by
law.py check (structure).

Run with python3 -I.
"""
import argparse
import glob
import html
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from law import folder_name, segments  # noqa: E402
from lib.files import files_under, module_of, out_of_sync, remove_empty_dirs, write_changed  # noqa: E402
from lib.paths import ROOT, rel  # noqa: E402
from lib.summary import PLACEHOLDER, placeholder_errors  # noqa: E402
from lib.text import ascii_slug, fill, natural, norm  # noqa: E402

ACCORDS = os.path.join(ROOT, "accords")
KALI_DIR = os.environ.get("KALI_DIR", os.path.expanduser("~/legal-data/kali/x"))
LEGI_TEXTES = os.environ.get("LEGI_TEXTES", os.path.expanduser("~/legal-data/legi/textes"))
DOCS = os.environ.get("ACCORDS_DIR", os.path.expanduser("~/legal-data/accords"))
OPEN_END = "2999-01-01"
HEADER = "Written by `python3 -I law-tools/sync/accords.py sync`: do not edit."

# Each source: kind, folder under accords/, title, url, module prefix, and
# the articles laid out. For kali and legi, an article is named by the id
# of one of its versions (every version is then read from the article's
# version list), and "module" overrides the prefix where a number repeats
# between the parts of the text.
SOURCES = [
    {
        "kind": "kali",
        "cid": "KALITEXT000036731682",
        "folder": "ani_2017_11_17_agirc_arrco",
        "title": "Accord national interprofessionnel du 17 novembre 2017 relatif au régime AGIRC-ARRCO de retraite complémentaire",
        "note": "Étendu et élargi par arrêté du 24 avril 2018 (JORF du 28 avril 2018). Texte consolidé de KALI.",
        "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000036731682",
        "module": "Agirc_arrco",
        "articles": ["KALIARTI000036731893", "KALIARTI000036731898", "KALIARTI000036731899", "KALIARTI000036731900", "KALIARTI000036731799"],
    },
    {
        "kind": "document",
        "folder": "agirc_arrco_circulaire_2019_1_drj",
        "title": "Circulaire Agirc-Arrco 2019-1-DRJ du 9 janvier 2019, réglementation applicable aux entreprises",
        "note": ("Circulaire de la Fédération Agirc-Arrco, qui gère le régime institué par l'accord national interprofessionnel "
                 "du 17 novembre 2017, sur les règles applicables aux entreprises à compter du 1er janvier 2019."),
        "url": "https://www.agirc-arrco.fr/wp-content/uploads/2021/10/2019-1-DRJ_Reglementation__applicable_aux_entreprises.pdf",
        "module": "Agirc_arrco_circulaire",
        "articles": [
            {
                "num": "fiche 4",
                "path": "",
                "versions": [
                    {"id": "AGIRC-ARRCO-CIRC-2019-1-DRJ-F4", "file": "agirc_arrco_circulaire_2019_1_drj", "debut": "2019-01-01", "fin": OPEN_END,
                     "start": r"^Les cotisations dues au titre du régime Agirc-Arrco sont réparties", "end": r"^II\.2\. Cas particuliers$",
                     "skip": [r"^Circulaire AGIRC-ARRCO – Entreprises", r"^\d+$"]},
                ],
            },
        ],
    },
    {
        "kind": "kali",
        "cid": "KALITEXT000036732007",
        "folder": "ani_2017_11_17_prevoyance_cadres",
        "title": "Accord national interprofessionnel du 17 novembre 2017 relatif à la prévoyance des cadres",
        "note": "Étendu par arrêté. Texte consolidé de KALI.",
        "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000036732007",
        "module": "Prevoyance_cadres",
        "articles": ["KALIARTI000036732016"],
    },
    {
        "kind": "kali",
        "cid": "KALITEXT000051473023",
        "folder": "convention_2024_11_15_assurance_chomage",
        "title": "Convention du 15 novembre 2024 relative à l'assurance chômage",
        "note": "Agréée par arrêté du 19 décembre 2024 (JORFTEXT000050797861), qui rend ses dispositions obligatoires. Texte consolidé de KALI.",
        "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000051473023",
        "module": "Unedic_2024",
        "articles": [
            {"id": "KALIARTI000051473037", "module": "Unedic_2024_convention"},
            {"id": "KALIARTI000051473052", "module": "Unedic_2024_convention"},
            {"id": "KALIARTI000051473909", "module": "Unedic_2024_reglement"},
            {"id": "KALIARTI000051474222", "module": "Unedic_2024_reglement"},
        ],
    },
    {
        "kind": "legi",
        "cid": "JORFTEXT000038829574",
        "folder": "decret_2019_797_assurance_chomage",
        "title": "Décret n° 2019-797 du 26 juillet 2019 relatif au régime d'assurance chômage",
        "note": "Annexe A : règlement d'assurance chômage. Texte consolidé de LEGI.",
        "url": "https://www.legifrance.gouv.fr/loda/id/JORFTEXT000038829574",
        "module": "Decret_2019_797",
        "articles": [
            {"id": "LEGIARTI000038869344", "module": "Reglement_chomage_2019"},
            {"id": "LEGIARTI000038869392", "module": "Reglement_chomage_2019"},
        ],
    },
    {
        "kind": "document",
        "folder": "convention_2017_04_14_assurance_chomage",
        "title": "Convention du 14 avril 2017 relative à l'assurance chômage",
        "note": "Agréée par arrêté du 4 mai 2017 (JORFTEXT000034598969), en vigueur du 1er octobre 2017 ; texte publié par l'Unédic.",
        "url": "https://www.unedic.org/ged/documents/regulatory_texts/pdf/TXT-CNV-1496138928665.pdf",
        "module": "Unedic_2017",
        "articles": [
            {
                "num": "4",
                "path": "",
                "versions": [
                    # The convention applies from 1 October 2017 (art. 14) until the
                    # règlement of décret n° 2019-797 replaces it on 1 November 2019.
                    {"id": "UNEDIC-CNV-2017-04-14-4", "file": "unedic_convention_2017_04_14", "debut": "2017-10-01", "fin": "2019-11-01",
                     "start": r"^§ 1er - Les contributions des employeurs et des salariés mentionnées", "end": r"^Page 3 sur 7$"},
                ],
            },
        ],
    },
    {
        "kind": "document",
        "folder": "agirc_arrco_parametres_apec",
        "title": "Cotisation Apec recouvrée par les institutions Agirc-Arrco, circulaires Agirc-Arrco des paramètres de l'année",
        "note": ("La cotisation des cadres à l'Association pour l'emploi des cadres est recouvrée par les institutions "
                 "Agirc-Arrco (protocole Agirc-Arrco - Apec) ; la circulaire des paramètres de chaque année en donne le taux, "
                 "sa répartition et son assiette."),
        "url": "https://www.agirc-arrco.fr/",
        "module": "Agirc_arrco",
        "articles": [
            {
                "num": "apec",
                "path": "",
                "versions": [
                    {"id": "AGIRC-ARRCO-CIRC-2020-22-DRJ", "file": "agirc_arrco_circulaire_2020_22_drj", "debut": "2021-01-01", "fin": "2025-01-01",
                     "url": "https://www.agirc-arrco.fr/wp-content/uploads/2021/11/2020-22-DRJ_Circulaire_Parametres-2020-2021.pdf",
                     "start": r"^COTISATIONS APEC RECOUVREES", "end": r"^5$"},
                    {"id": "AGIRC-ARRCO-CIRC-2024-18-DRJ", "file": "agirc_arrco_circulaire_2024_18_drj", "debut": "2025-01-01", "fin": "2026-01-01",
                     "url": "https://www.agirc-arrco.fr/storage/2024/12/CirculaireAgircArrco2024_18drj.pdf",
                     "start": r"^Cotisation APEC recouvrée", "end": r"^Valeur d’achat du point"},
                    {"id": "AGIRC-ARRCO-CIRC-2025-16-SG-DRJ", "file": "agirc_arrco_circulaire_2025_16_sg_drj", "debut": "2026-01-01", "fin": OPEN_END,
                     "url": "https://www.agirc-arrco.fr/storage/CirculaireAgircArrco2025-16sg-drj.pdf",
                     "start": r"^Cotisation APEC recouvrée", "end": r"^Valeur d’achat du point", "skip": [r"^￼$"]},
                ],
            },
        ],
    },
    {
        "kind": "document",
        "folder": "ags_taux_de_cotisation",
        "title": "Taux de la cotisation au régime de garantie des salaires, décisions du conseil d'administration de l'AGS",
        "note": ("Le conseil d'administration de l'Association pour la gestion du régime de garantie des créances des salariés "
                 "fixe le taux de la cotisation des employeurs (code du travail, art. L. 3253-18) ; chaque version cite la "
                 "publication de la décision : circulaire de l'Unédic, communiqué de l'AGS."),
        "url": "https://www.ags-garantie-salaires.org/a-la-une/communiques-de-presse",
        "module": "Ags",
        "articles": [
            {
                "num": "taux",
                "path": "",
                "versions": [
                    {"id": "UNEDIC-CIRC-2017-19", "file": "unedic_circulaire_2017_19", "debut": "2017-07-01", "fin": "2024-01-01",
                     "url": "https://www.unedic.org/ged/documents/circulars/pdf/PRE-CIRC-Ci2017-19.pdf",
                     "start": r"^Le Conseil d’administration de l’Association pour la gestion", "end": r"^Toutefois, les employeurs"},
                    {"id": "AGS-CP-2023-11-27", "file": "ags_cp_2023_11_27", "debut": "2024-01-01", "fin": "2024-07-01",
                     "url": "https://www.ags-garantie-salaires.org/files/ags-theme/ags/2023/CP%20AGS%20Taux%20de%20cotisation%20AGS%200,20.pdf",
                     "start": r"^Compte tenu de la conjoncture", "end": r"^Un contexte économique dégradé"},
                    {"id": "AGS-CP-2024-06-18", "file": "ags_cp_2024_06_18", "debut": "2024-07-01", "fin": OPEN_END,
                     "url": "https://www.ags-garantie-salaires.org/files/ags-theme/ags/2024/CP%20taux%20de%20cotisation%20AGS%20025%20.pdf",
                     "start": r"^Au regard de la situation économique", "end": r"^Le taux de cotisation patronale AGS est fixé"},
                ],
                # Decisions keeping the rate: no new version.
                "confirmed": [
                    {"id": "AGS-CP-2025-12-17", "file": "ags_cp_2025_12_17",
                     "url": "https://www.ags-garantie-salaires.org/a-la-une/communiques-de-presse/maintien-du-taux-de-cotisations-AGS",
                     "start": r"^Le taux de cotisation est fixé chaque année", "end": r"^Télécharger le communiqué"},
                ],
            },
        ],
    },
    # Conventions collectives de branche: the clauses an employer applies to pay
    # (minimum wages by classification, notice, dismissal indemnity, pay floors
    # of the working-time arrangements), for the branches most common among
    # small companies. One folder per text; the salary grids, rewritten by each
    # salary agreement, are one article per grid with its versions named.
    {
        "kind": "kali",
        "folder": "idcc_1486_salaires_minimaux",
        "title": "Bureaux d'études techniques, cabinets d'ingénieurs-conseils et sociétés de conseils (IDCC 1486), salaires minimaux hiérarchiques",
        "note": ("Grilles des salaires minimaux hiérarchiques mensuels bruts des ETAM et des ingénieurs et cadres, fixées par les accords "
                 "de salaires successifs de la branche, chacun étendu par arrêté et en vigueur le premier jour du mois civil suivant "
                 "la publication de l'arrêté d'extension (au plus tôt le 1er janvier 2025 pour l'accord du 26 juin 2024). Texte de KALI."),
        "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALICONT000005635173",
        "module": "Idcc1486_salaires",
        "articles": [
            {"num": "etam", "versions": [
                {"id": "KALIARTI000046033601", "debut": "2022-08-01", "fin": "2023-01-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000046033597"},
                {"id": "KALIARTI000046816912", "debut": "2023-01-01", "fin": "2025-01-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000046033597"},
                {"id": "KALIARTI000050228718", "debut": "2025-01-01", "fin": OPEN_END, "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000050228699"},
            ]},
            {"num": "ingenieurs et cadres", "versions": [
                {"id": "KALIARTI000046033602", "debut": "2022-08-01", "fin": "2025-01-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000046033597"},
                {"id": "KALIARTI000050228718", "debut": "2025-01-01", "fin": OPEN_END, "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000050228699"},
            ]},
        ],
    },
    {
        "kind": "kali",
        "folder": "idcc_1486_convention_2021",
        "title": "Convention collective nationale des bureaux d'études techniques, des cabinets d'ingénieurs-conseils et des sociétés de conseils du 15 décembre 1987 mise à jour par avenant n° 46 du 16 juillet 2021 (IDCC 1486)",
        "note": "Étendue par arrêté du 5 avril 2023 (JORF du 28 avril 2023), en vigueur le 1er mai 2023. Texte consolidé de KALI.",
        "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000044253019",
        "module": "Idcc1486_ccn",
        "articles": ["KALIARTI000047513833", "KALIARTI000047513839"],
    },
    {
        "kind": "kali",
        "folder": "idcc_1486_convention_1987",
        "title": "Convention collective nationale des bureaux d'études techniques, des cabinets d'ingénieurs-conseils et des sociétés de conseils du 15 décembre 1987 (IDCC 1486)",
        "note": "Étendue par arrêté du 13 avril 1988 ; remplacée le 1er mai 2023 par sa mise à jour de l'avenant n° 46 du 16 juillet 2021. Texte consolidé de KALI.",
        "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000005679895",
        "module": "Idcc1486_ccn_1987",
        "articles": ["KALIARTI000005851434", "KALIARTI000005851444", "KALIARTI000005851447"],
    },
    {
        "kind": "kali",
        "folder": "idcc_1486_accord_1999_06_22_duree_du_travail",
        "title": "Accord du 22 juin 1999 relatif à la durée du travail (application de la loi du 13 juin 1998), bureaux d'études techniques, cabinets d'ingénieurs-conseils et sociétés de conseils (IDCC 1486)",
        "note": "Étendu par arrêté du 21 décembre 1999 (JORF du 24 décembre 1999) ; chapitre II, article 4, réécrit par l'avenant du 1er avril 2014 et par l'avenant du 13 décembre 2022. Texte consolidé de KALI.",
        "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000005679936",
        "module": "Idcc1486_duree_travail",
        "articles": ["KALIARTI000005851638", "KALIARTI000049764138"],
    },
    {
        "kind": "kali",
        "folder": "idcc_1979_salaires_minimaux",
        "title": "Hôtels, cafés, restaurants (IDCC 1979), salaires minima conventionnels",
        "note": ("Grille des salaires minima horaires bruts par niveau et échelon, fixée par les avenants de salaires successifs à la "
                 "convention collective nationale du 30 avril 1997, chacun étendu par arrêté et en application le 1er jour du mois "
                 "suivant la publication de l'arrêté d'extension. Texte de KALI."),
        "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALICONT000005635534",
        "module": "Idcc1979_salaires",
        "articles": [
            {"num": "grille", "versions": [
                {"id": "KALIARTI000045457447", "debut": "2022-04-01", "fin": "2023-10-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000045457442"},
                {"id": "KALIARTI000048150975", "debut": "2023-10-01", "fin": "2024-12-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000048150970"},
                {"id": "KALIARTI000050394795", "debut": "2024-12-01", "fin": OPEN_END, "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000050394790"},
            ]},
        ],
    },
    {
        "kind": "kali",
        "folder": "idcc_2216_salaires_minimaux",
        "title": "Commerce de détail et de gros à prédominance alimentaire (IDCC 2216), salaires minima conventionnels hiérarchiques",
        "note": ("Grille des salaires minima conventionnels hiérarchiques par niveau, fixée par les avenants de salaires successifs à "
                 "la convention collective nationale du 12 juillet 2001, chacun étendu par arrêté et applicable le 1er jour du mois "
                 "suivant la publication de l'arrêté d'extension. Texte de KALI."),
        "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALICONT000005635085",
        "module": "Idcc2216_salaires",
        "articles": [
            {"num": "grille", "versions": [
                {"id": "KALIARTI000046033740", "debut": "2022-09-01", "fin": "2022-12-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000046033732"},
                {"id": "KALIARTI000046598737", "debut": "2022-12-01", "fin": "2023-09-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000046598729"},
                {"id": "KALIARTI000047866390", "debut": "2023-09-01", "fin": "2024-01-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000047866382"},
                {"id": "KALIARTI000049067577", "debut": "2024-01-01", "fin": "2024-08-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000049067571"},
                {"id": "KALIARTI000049870258", "debut": "2024-08-01", "fin": "2025-08-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000049870250"},
                {"id": "KALIARTI000051947563", "debut": "2025-08-01", "fin": "2026-08-01", "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000051947555"},
                {"id": "KALIARTI000054434587", "debut": "2026-08-01", "fin": OPEN_END, "url": "https://www.legifrance.gouv.fr/conv_coll/id/KALITEXT000054434579"},
            ]},
        ],
    },
]

HEADING = re.compile(
    r"^###\s+Version\s+(?:du\s+(\d{4}-\d{2}-\d{2})\s+au\s+(\d{4}-\d{2}-\d{2})|à\s+compter\s+du\s+(\d{4}-\d{2}-\d{2}))\s*\|\s*(\S+)\s*$"
)


# ---------------------------------------------------------------- reading sources

def text_of(el):
    """Paragraphs of an XML CONTENU block (LEGI and KALI), as law text."""
    if el is None:
        return ""
    s = ET.tostring(el, encoding="unicode", method="html")
    s = re.sub(r"<br\s*/?>|</p>|</div>|</tr>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace(" ", " ")
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def xml_file(kind, art_id, cid=None):
    """The XML file of an article version: in the KALI dump, at the path its id
    gives (article/KALI/ARTI/00/00/36/73/18/KALIARTI000036731893.xml); in the
    LEGI extract, at that path under the folder of its text."""
    d = re.match(r"^[A-Z]+(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})\d{2}$", art_id)
    if not d:
        sys.exit(f"{art_id}: not an article id")
    tail = os.path.join("article", art_id[:4], "ARTI", *d.groups(), art_id + ".xml")
    if kind == "kali":
        found = glob.glob(os.path.join(KALI_DIR, "kali", "*", tail))
    else:
        found = glob.glob(os.path.join(LEGI_TEXTES, "legi", "global", "*", "*", "*", "TEXT", "*", "*", "*", "*", "*", cid, tail))
    if not found:
        sys.exit(f"{art_id} not found under {KALI_DIR if kind == 'kali' else LEGI_TEXTES}")
    return found[0]


def read_version(kind, art_id, cid=None):
    r = ET.parse(xml_file(kind, art_id, cid)).getroot()
    ma = r.find("META/META_SPEC/META_ARTICLE")
    crumbs, tm = [], r.find("CONTEXTE/TEXTE/TM")
    while tm is not None:
        t = tm.find("TITRE_TM")
        if t is not None and t.text:
            crumbs.append(re.sub(r"\s+", " ", t.text).strip())
        tm = tm.find("TM")
    others = [l.get("id") for l in r.iter("LIEN_ART")]
    return {
        "id": art_id,
        "num": (ma.findtext("NUM") or "").strip(),
        "debut": ma.findtext("DATE_DEBUT") or "",
        "fin": ma.findtext("DATE_FIN") or OPEN_END,
        "path": " > ".join(crumbs),
        "body": text_of(r.find("BLOC_TEXTUEL/CONTENU")),
        "others": others,
    }


def doc_lines(name):
    p = os.path.join(DOCS, "text", name + ".txt")
    if not os.path.exists(p):
        sys.exit(f"{p} missing: run accords.py text")
    return open(p, encoding="utf-8").read().split("\n")


def doc_body(v):
    """The lines of a document version, from its start line to its end line
    (excluded), as paragraphs: a line ending a sentence or a list item ends
    its paragraph."""
    lines = doc_lines(v["file"])
    start = next((i for i, l in enumerate(lines) if re.search(v["start"], l.strip())), None)
    if start is None:
        sys.exit(f"{v['id']}: start line not found in {v['file']}")
    end = next((i for i in range(start + 1, len(lines)) if re.search(v["end"], lines[i].strip())), len(lines))
    paras, cur = [], []
    for l in lines[start:end]:
        l = l.strip()
        if not l or l.startswith("=== page") or any(re.search(x, l) for x in v.get("skip", [])):
            continue
        cur.append(l)
        if re.search(r"[.;:]$", l):
            paras.append(" ".join(cur))
            cur = []
    if cur:
        paras.append(" ".join(cur))
    return "\n\n".join(paras)


def articles():
    """Every article laid out: [{source, num, path, module, versions: [...]}], versions oldest first."""
    out = []
    for src in SOURCES:
        for a in src["articles"]:
            a = a if isinstance(a, dict) else {"id": a}
            if src["kind"] == "document":
                vs = [dict(v, num=a["num"], path=a["path"], body=doc_body(v)) for v in a["versions"]]
                conf = [dict(v, body=doc_body(v)) for v in a.get("confirmed", [])]
                out.append({"source": src, "num": a["num"], "path": a["path"], "module": a.get("module", src["module"]),
                            "versions": vs, "confirmed": conf})
                continue
            if "versions" in a:
                # Versions named one by one: a clause rewritten by later agreements
                # (a salary grid replaced by the next salary agreement), each version
                # an article of its own text in KALI, which keeps the replaced ones
                # in force. The dates are those of each agreement's effect, its
                # extension arrêté and its clause on the date of effect.
                vs = [dict(read_version("kali", v["id"]), debut=v["debut"], fin=v["fin"], url=v.get("url"), num=a["num"], path=a.get("path", ""))
                      for v in a["versions"]]
                out.append({"source": src, "num": a["num"], "path": a.get("path", ""), "module": a.get("module", src["module"]),
                            "versions": vs, "confirmed": []})
                continue
            first = read_version(src["kind"], a["id"], src.get("cid"))
            # The version list of a LEGI article also names its JORF original, not in the extract.
            prefix = "KALIARTI" if src["kind"] == "kali" else "LEGIARTI"
            ids = sorted({i for i in first["others"] if i.startswith(prefix)} | {a["id"]})
            vs = [read_version(src["kind"], i, src.get("cid")) for i in ids]
            vs = sorted([v for v in vs if v["fin"] > v["debut"] or v["id"] == a["id"]], key=lambda v: (v["debut"], v["id"]))
            out.append({"source": src, "num": first["num"], "path": vs[-1]["path"], "module": a.get("module", src["module"]),
                        "versions": vs, "confirmed": []})
    return out


# ---------------------------------------------------------------- layout

def place(a, ext):
    folders = [ACCORDS, a["source"]["folder"]] + [folder_name(x) for x in segments(a["path"])]
    return os.path.join(*folders), f"article_{ascii_slug(a['num'])}{ext}"


def heading(v):
    dates = f"à compter du {v['debut']}" if v["fin"] == OPEN_END else f"du {v['debut']} au {v['fin']}"
    return f"### Version {dates} | {v['id']}"


def article_content(a):
    src = a["source"]
    where = " ; ".join(segments(a["path"]))
    lines = [f"## {src['title']}, article {a['num']}", ""]
    if where:
        lines += ["_" + where + "_", ""]
    lines.append(f"Source : {src['url']}")
    for v in a["versions"]:
        lines += ["", heading(v)]
        if v.get("url"):
            lines += ["", f"Source : {v['url']}"]
        lines += ["", fill(v["body"])]
    for c in a.get("confirmed", []):
        lines += ["", f"### Décision confirmant le taux | {c['id']}", "", f"Source : {c['url']}", "", fill(c["body"])]
    return "\n".join(lines) + "\n"


def catala_files():
    return files_under(ACCORDS, ".catala_fr")


def plan():
    """Every file sync writes: {path: content}."""
    out, folders = {}, {}
    impl = set(catala_files())

    def folder(p):
        return folders.setdefault(p, {"titles": set(), "dirs": set(), "articles": []})

    for a in articles():
        src = a["source"]
        root = os.path.join(ACCORDS, src["folder"])
        folder(ACCORDS)["dirs"].add(root)
        folder(root)["titles"].add(src["title"])
        d, name = place(a, ".catala_fr")
        f = os.path.join(d, name)
        if f not in impl:
            d, name = place(a, ".md")
            f = os.path.join(d, name)
            out[f] = article_content(a)
        parent = root
        for seg in segments(a["path"]):
            child = os.path.join(parent, folder_name(seg))
            folder(parent)["dirs"].add(child)
            folder(child)["titles"].add(seg)
            parent = child
        folder(os.path.dirname(f))["articles"].append((natural(a["num"]), a["num"], f))
    sources = {os.path.join(ACCORDS, s["folder"]): s for s in SOURCES}
    for p, fo in folders.items():
        if p == ACCORDS:
            lines = ["# Accords", "", "Texts of social law outside the codes: agreements of the social partners (KALI), annexes of décrets",
                     "with their own numbering (LEGI), decisions published by the joint bodies (Unédic, AGS). " + HEADER, ""]
            for c in sorted(fo["dirs"]):
                lines.append(f"- [{sources[c]['title']}]({os.path.basename(c)}/README.md)")
            out[os.path.join(p, "README.md")] = "\n".join(lines) + "\n"
            continue
        title = " / ".join(sorted(fo["titles"]))
        lines = [f"# {title}", ""]
        if p in sources:
            lines += [sources[p]["note"], "", f"Source : {sources[p]['url']}", ""]
        lines.append(HEADER)
        if fo["dirs"]:
            lines += ["", "## Subdivisions", ""]
            for c in sorted(fo["dirs"]):
                lines.append(f"- [{' / '.join(sorted(folders[c]['titles']))}]({os.path.basename(c)}/README.md)")
        if fo["articles"]:
            lines += ["", "## Articles", ""]
            for _, num, f in sorted(fo["articles"]):
                if f.endswith(".catala_fr"):
                    lines.append(f"- [Article {num}]({os.path.basename(f)}): in Catala, module {module_of(f)}")
                else:
                    lines.append(f"- [Article {num}]({os.path.basename(f)})")
        out[os.path.join(p, "README.md")] = "\n".join(lines) + "\n"
    return out


def generated_files():
    return set(files_under(ACCORDS, ".md"))


# ---------------------------------------------------------------- commands

def cmd_sync(args):
    want = plan()
    for p in generated_files() - set(want):
        os.remove(p)
    write_changed(want)
    remove_empty_dirs(ACCORDS)
    print(f"accords: {len(want)} files")


def tag(module, debut):
    return f"{module.replace('_', '')}_{debut.replace('-', '_')}"


def cmd_implement(args):
    md = os.path.abspath(args.file)
    hit = None
    for a in articles():
        d, name = place(a, ".md")
        if os.path.join(d, name) == md:
            hit = a
    if not hit:
        sys.exit(f"{args.file}: no article of accords.py sources")
    d, name = place(hit, ".catala_fr")
    out = os.path.join(d, name)
    if os.path.exists(out):
        sys.exit(f"{rel(out)} exists")
    module = f"{hit['module']}_{ascii_slug(hit['num'])}".capitalize() if not hit["module"][0].isupper() else f"{hit['module']}_{ascii_slug(hit['num'])}"
    vs = [v for v in hit["versions"] if v["debut"] >= args.since or v["fin"] > args.since]
    ctors = "\n".join(f"  -- {tag(hit['module'], v['debut'])}" for v in vs)
    picker = ["champ d'application TexteApplicable:", "  étiquette avant_premiere_version", "  définition texte égal à AucunTexte"]
    prev = "avant_premiere_version"
    for i, v in enumerate(vs):
        picker += ["", f"  étiquette version_{i + 1}", f"  exception {prev}",
                   f"  définition texte sous condition date_appréciation >= |{v['debut']}|", f"  conséquence égal à {tag(hit['module'], v['debut'])}"]
        prev = f"version_{i + 1}"
    if vs[-1]["fin"] != OPEN_END:
        picker += ["", f"  exception {prev}", f"  définition texte sous condition date_appréciation >= |{vs[-1]['fin']}|",
                   "  conséquence égal à AucunTexte"]
    head, _ = article_content(dict(hit, versions=[], confirmed=[])).rstrip("\n"), None
    body = []
    for v in vs:
        body += [heading(v), ""] + ([f"Source : {v['url']}", ""] if v.get("url") else []) + [fill(v["body"]), ""]
    text = f"""> Module {module}

{head}

{PLACEHOLDER} Versions tenues : une section par
version ci-dessous. Avant le {vs[0]['debut']}, pas de règle : TexteApplicable
donne AucunTexte.

```catala-metadata
déclaration énumération Texte:
  -- AucunTexte
{ctors}

déclaration champ d'application TexteApplicable:
  entrée date_appréciation contenu date
  résultat texte contenu Texte
```

### Texte applicable

```catala
{chr(10).join(picker)}
```

{chr(10).join(body).rstrip()}

### Tests
"""
    os.makedirs(d, exist_ok=True)
    open(out, "w").write(text)
    if os.path.exists(md):
        os.remove(md)
    subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "law.py"), "links"], check=True)
    cmd_sync(args)
    print(rel(out))


def sections(path):
    """(heading match or bad heading, quoted paragraphs) for each version heading."""
    text = re.sub(r"```.*?```", "\n\n", open(path).read(), flags=re.S)
    out, cur, paras = [], None, []
    for block in re.split(r"\n\s*\n", text):
        lines = [l for l in block.strip().split("\n") if l.strip()]
        if not lines:
            continue
        if lines[0].startswith("#"):
            if cur:
                out.append((cur, paras))
            cur, paras = None, []
            if lines[0].startswith("### Version"):
                m = HEADING.match(lines[0].strip())
                if not m:
                    out.append((lines[0], None))
                cur = m
            lines = lines[1:]
            if not lines:
                continue
        if cur is None:
            continue
        p = " ".join(lines)
        if p.startswith(("|", "(", ">", "Source : ")) or p.strip() == "[...]":
            continue
        paras.append(p)
    if cur:
        out.append((cur, paras))
    return out


def check_catala(errors):
    by_file = {}
    for a in articles():
        d, name = place(a, ".catala_fr")
        by_file[os.path.join(d, name)] = a
    n = 0
    for f in catala_files():
        a = by_file.get(f)
        if not a:
            errors.append(f"{rel(f)}: no article of the sources sits here")
            continue
        versions = {v["id"]: v for v in a["versions"]}
        held = []
        for m, paras in sections(f):
            if paras is None:
                errors.append(f"{rel(f)}: malformed version heading: {m}")
                continue
            start, end, open_start, vid = m.groups()
            start, end = start or open_start, end or OPEN_END
            v = versions.get(vid)
            if not v:
                errors.append(f"{rel(f)}: {vid} is no version of article {a['num']}")
                continue
            if (v["debut"], v["fin"]) != (start, end):
                errors.append(f"{rel(f)}: {vid}: the source says {v['debut']} -> {v['fin']}, the heading says {start} -> {end}")
            nbody = norm(v["body"])
            for p in paras:
                if norm(p) not in nbody:
                    errors.append(f"{rel(f)}: {vid}: not in the text of this version: {p[:90]}...")
            held.append(v)
            n += 1
        if not held:
            errors.append(f"{rel(f)}: no version heading")
            continue
        last = max(v["debut"] for v in held)
        for v in a["versions"]:
            if v["debut"] > last and v["fin"] > v["debut"]:
                errors.append(f"{rel(f)}: version {v['id']} from {v['debut']} is not held (the text changed: add it to the rule)")
    return n


def cmd_check(args):
    errors = []
    n = check_catala(errors)
    errors += placeholder_errors(catala_files())
    want = plan()
    for p in out_of_sync(want, generated_files()):
        errors.append(f"{rel(p)}: not what sync writes (run accords.py sync)")
    print(f"accords: {len(catala_files())} articles in Catala, {n} versions checked; {len(want)} files compared with the sources")
    for e in errors:
        print("error:", e)
    sys.exit(1 if errors else 0)


def cmd_text(args):
    """raw/<name>.pdf -> text/<name>.txt (PDFKit), raw/<name>.html -> text/<name>.txt."""
    raw, out = os.path.join(DOCS, "raw"), os.path.join(DOCS, "text")
    os.makedirs(out, exist_ok=True)
    tool = None
    for f in sorted(os.listdir(raw)):
        name, ext = os.path.splitext(f)
        dest = os.path.join(out, name + ".txt")
        if ext == ".pdf":
            if tool is None:
                tool = os.path.join(out, ".pdf_text")
                subprocess.run(["swiftc", "-O", os.path.join(os.path.dirname(os.path.abspath(__file__)), "macos", "pdf_text.swift"), "-o", tool], check=True)
            subprocess.run([tool, os.path.join(raw, f), dest], check=True, stderr=subprocess.DEVNULL)
        elif ext == ".html":
            s = open(os.path.join(raw, f), encoding="utf-8").read()
            s = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", "", s)
            s = re.sub(r"(?i)<br\s*/?>|</p>|</h\d>|</li>|</div>", "\n", s)
            s = html.unescape(re.sub(r"<[^>]+>", "", s)).replace(" ", " ")
            lines = [re.sub(r"[ \t]+", " ", l).strip() for l in s.split("\n")]
            open(dest, "w", encoding="utf-8").write("\n".join(l for l in lines if l) + "\n")
        print(dest)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = a.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync")
    sub.add_parser("check")
    sub.add_parser("text")
    i = sub.add_parser("implement")
    i.add_argument("file")
    i.add_argument("--since", default="0000-00-00", help="hold the versions in force on this day or later")
    args = a.parse_args()
    {"sync": cmd_sync, "check": cmd_check, "implement": cmd_implement, "text": cmd_text}[args.cmd](args)


if __name__ == "__main__":
    main()
