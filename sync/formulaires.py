#!/usr/bin/env python3
"""Tax forms (formulaires) of the DGFiP, laid out like the codes: one folder
per form and year (millésime), one file per part of the form (a cadre, or a
section of the notice that applies to the whole form). Each file holds the
lines printed on the form for that part, then the text of its notice.

The PDF files come from impots.gouv.fr (URLs below) and live in
$IMPOTS_DIR/pdf (default ~/legal-data/impots); law-tools/sync/anc_lines.sh turns
them into lines of text with their position (IMPOTS_DIR as ANC_DIR):

    ANC_DIR=~/legal-data/impots law-tools/sync/anc_lines.sh

  formulaires.py sync       write formulaires/ from the PDF lines
  formulaires.py check      check formulaires/ is what sync writes, and that
                            every part in Catala quotes its text
  formulaires.py implement formulaires/.../article_cadre_b.md
                            turn a part into a part in Catala (Ca3_2026_cadre_b)

A part in Catala (article_<part>.catala_fr) replaces its .md, as for the
codes and the ANC regulations: law.py links writes its link in modules/.
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import normes  # noqa: E402  (blocks, wrap, right_margin, unquoted)
from lib.files import files_under, out_of_sync, write_changed  # noqa: E402
from lib.paths import ROOT, rel  # noqa: E402
from lib.pdflines import Line, read_tsv  # noqa: E402
from lib.summary import PLACEHOLDER, placeholder_errors  # noqa: E402

FORMS = os.path.join(ROOT, "formulaires")
IMPOTS_DIR = os.environ.get("IMPOTS_DIR", os.path.expanduser("~/legal-data/impots"))

SOURCES = [
    {
        "dir": "dgfip/3310_ca3_sd/2026",
        "module": "Ca3_2026",
        "name": "3310-CA3-SD",
        "title": "Taxe sur la valeur ajoutée et taxes assimilées, régime du réel normal et mini réel",
        "year": 2026,
        "cerfa": "10963*31",
        # Day the PDF files were taken from impots.gouv.fr (CRPA art. L322-1: source and date named).
        "retrieved": "2026-12-12",
        "notice_no": "50449#29",
        "form": "3310-ca3-sd_5377",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/3310-ca3-sd/2026/3310-ca3-sd_5377.pdf",
        "notice": "3310-ca3-sd_5426",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/3310-ca3-sd/2026/3310-ca3-sd_5426.pdf",
        # Each part: the first line of its text and the first line after it, on the form and in the notice.
        "parts": [
            {"num": "arrondis", "label": "arrondis", "title": "Les arrondis fiscaux",
             "notice": ("LES ARRONDIS FISCAUX", "II. CADRE RÉSERVÉ À LA CORRESPONDANCE")},
            {"num": "cadre_a", "label": "cadre A", "title": "Montant des opérations réalisées",
             "form": ("MONTANT DES OPÉRATIONS RÉALISÉES", "DÉCOMPTE DE LA TVA À PAYER"),
             "notice": ("CADRE A : MONTANT DES OPÉRATIONS RÉALISÉES", "CADRE B : DÉCOMPTE DE LA TVA À PAYER")},
            {"num": "cadre_b", "label": "cadre B", "title": "Décompte de la TVA à payer",
             "form": ("DÉCOMPTE DE LA TVA À PAYER", None),
             "notice": ("CADRE B : DÉCOMPTE DE LA TVA À PAYER", "VI. ANNEXE N° 3310 A À LA DÉCLARATION N°3310-CA3")},
        ],
    },
    {
        # Impôt sur les sociétés: the declaration, its annexe and its notice are one PDF.
        "dir": "dgfip/2065_sd/2026",
        "module": "F2065_2026",
        "name": "2065-SD",
        "title": "Impôt sur les sociétés, déclaration de résultat et annexe n° 2065 bis-SD",
        "year": 2026,
        "cerfa": "11084*28",
        "retrieved": "2026-12-12",
        "notice_no": "2065-SD, pages 3 à 5 du formulaire",
        "form": "2065-sd_5381",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2065-sd/2026/2065-sd_5381.pdf",
        "notice": "2065-sd_5381",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2065-sd/2026/2065-sd_5381.pdf",
        "parts": [
            {"num": "2065", "label": "formulaire n° 2065-SD", "title": "Impôt sur les sociétés",
             "form_pages": (1, 1), "notice_pages": (3, 5)},
            {"num": "2065_bis", "label": "annexe n° 2065 bis-SD", "title": "Annexe au formulaire n° 2065-SD",
             "form_pages": (2, 2)},
        ],
    },
    {
        "dir": "dgfip/2033_sd/2026",
        "module": "F2033_2026",
        "name": "2033-SD",
        "title": "Liasse BIC/IS, régime simplifié d'imposition (tableaux n° 2033-A-SD à 2033-G-SD)",
        "year": 2026,
        "cerfa": "15948*08",
        "retrieved": "2026-12-12",
        "notice_no": "50448#28",
        "form": "2033-sd_5394",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2033-sd/2026/2033-sd_5394.pdf",
        "notice": "2033-sd_5395",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2033-sd/2026/2033-sd_5395.pdf",
        "parts": [
            {"num": "arrondis", "label": "arrondis", "title": "Les arrondis fiscaux",
             "notice": ("Les arrondis fiscaux", "Case à cocher \"néant\"")},
            {"num": "2033_a", "label": "tableau n° 2033-A-SD", "title": "Bilan simplifié",
             "form_pages": (1, 1),
             "notice": ("N° 2033-A-SD - BILAN SIMPLIFIÉ", "N° 2033-B-SD - COMPTE DE RÉSULTAT SIMPLIFIÉ (en liste)")},
            {"num": "2033_b", "label": "tableau n° 2033-B-SD", "title": "Compte de résultat simplifié de l'exercice (en liste)",
             "form_pages": (2, 2),
             "notice": ("N° 2033-B-SD - COMPTE DE RÉSULTAT SIMPLIFIÉ (en liste)", "N° 2033-C-SD IMMOBILISATIONS - AMORTISSEMENTS - PLUS- VALUES - MOINS-VALUES")},
            {"num": "2033_c", "label": "tableau n° 2033-C-SD", "title": "Immobilisations, amortissements, plus-values, moins-values",
             "form_pages": (3, 3),
             "notice": ("N° 2033-C-SD IMMOBILISATIONS - AMORTISSEMENTS - PLUS- VALUES - MOINS-VALUES", "N° 2033-D-SD RELEVÉ DES PROVISIONS - AMORTISSEMENTS DÉROGATOIRES - DÉFICITS")},
            {"num": "2033_d", "label": "tableau n° 2033-D-SD", "title": "Relevé des provisions, amortissements dérogatoires, déficits reportables, divers",
             "form_pages": (4, 4),
             "notice": ("N° 2033-D-SD RELEVÉ DES PROVISIONS - AMORTISSEMENTS DÉROGATOIRES - DÉFICITS", "N° 2033-E-SD DETERMINATION DES EFFECTIFS ET DE LA VALEUR AJOUTEE")},
            {"num": "2033_e", "label": "tableau n° 2033-E-SD", "title": "Détermination des effectifs et de la valeur ajoutée",
             "form_pages": (5, 5),
             "notice": ("N° 2033-E-SD DETERMINATION DES EFFECTIFS ET DE LA VALEUR AJOUTEE", "N° 2033-F-SD - COMPOSITION DU CAPITAL SOCIAL")},
            {"num": "2033_f", "label": "tableau n° 2033-F-SD", "title": "Composition du capital social",
             "form_pages": (6, 6),
             "notice": ("N° 2033-F-SD - COMPOSITION DU CAPITAL SOCIAL", "N° 2033-G-SD - FILIALES ET PARTICIPATIONS")},
            {"num": "2033_g", "label": "tableau n° 2033-G-SD", "title": "Filiales et participations",
             "form_pages": (7, 7),
             "notice": ("N° 2033-G-SD - FILIALES ET PARTICIPATIONS", "N° 2069-RCI-SD - RÉDUCTIONS ET CRÉDITS D'IMPÔT DE L'EXERCICE")},
        ],
    },
    {
        "dir": "dgfip/2050_liasse/2026",
        "module": "F2050_2026",
        "name": "2050-LIASSE",
        "title": "Liasse BIC/IS, régime réel normal (tableaux n° 2050-SD à 2059-G-SD)",
        "year": 2026,
        "cerfa": "15949*08",
        "retrieved": "2026-12-12",
        "notice_no": "50446#28",
        "form": "2050-liasse_5320",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2050-liasse/2026/2050-liasse_5320.pdf",
        "notice": "2032-not-sd_5323",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2032-not-sd/2026/2032-not-sd_5323.pdf",
        "parts": [
            {"num": "arrondis", "label": "arrondis", "title": "Les arrondis fiscaux",
             "notice": ("Les arrondis fiscaux", "Case à cocher \"néant\"")},
            {"num": "2050", "label": "tableau n° 2050-SD", "title": "Bilan, actif",
             "form_pages": (1, 1),
             "notice": ("BILAN - ACTIF", "BILAN PASSIF AVANT RÉPARTITION")},
            {"num": "2051", "label": "tableau n° 2051-SD", "title": "Bilan, passif avant répartition",
             "form_pages": (2, 2),
             "notice": ("BILAN PASSIF AVANT RÉPARTITION", "COMPTE DE RÉSULTAT DE L'EXERCICE (en liste)")},
            {"num": "2052", "label": "tableau n° 2052-SD", "title": "Compte de résultat de l'exercice (en liste)",
             "form_pages": (3, 3),
             "notice": ("COMPTE DE RÉSULTAT DE L'EXERCICE (en liste)", "COMPTE DE RÉSULTAT DE L'EXERCICE (suite)")},
            {"num": "2053", "label": "tableau n° 2053-SD", "title": "Compte de résultat de l'exercice (suite)",
             "form_pages": (4, 4),
             "notice": ("COMPTE DE RÉSULTAT DE L'EXERCICE (suite)", "N° 2054")},
            {"num": "2054", "label": "tableau n° 2054-SD", "title": "Immobilisations",
             "form_pages": (5, 5),
             "notice": ("N° 2054", "N° 2055")},
            {"num": "2054_bis", "label": "tableau n° 2054 bis-SD", "title": "Tableau des écarts de réévaluation sur immobilisations amortissables",
             "form_pages": (6, 6)},
            {"num": "2055", "label": "tableau n° 2055-SD", "title": "Amortissements",
             "form_pages": (7, 7),
             "notice": ("N° 2055", "PROVISIONS INSCRITES AU BILAN")},
            {"num": "2056", "label": "tableau n° 2056-SD", "title": "Provisions inscrites au bilan",
             "form_pages": (8, 8),
             "notice": ("PROVISIONS INSCRITES AU BILAN", "ÉTAT DES ÉCHÉANCES DES CRÉANCES ET DES DETTES")},
            {"num": "2057", "label": "tableau n° 2057-SD", "title": "État des échéances des créances et des dettes à la clôture de l'exercice",
             "form_pages": (9, 9),
             "notice": ("ÉTAT DES ÉCHÉANCES DES CRÉANCES ET DES DETTES", "DÉTERMINATION DU RÉSULTAT FISCAL")},
            {"num": "2058_a", "label": "tableau n° 2058-A-SD", "title": "Détermination du résultat fiscal",
             "form_pages": (10, 10),
             "notice": ("DÉTERMINATION DU RÉSULTAT FISCAL", "DÉFICITS, INDEMNITES POUR CONGÉS À PAYER ET PROVISIONS NON DÉDUCTIBLES")},
            {"num": "2058_b", "label": "tableau n° 2058-B-SD", "title": "Déficits, indemnités pour congés à payer et provisions non déductibles",
             "form_pages": (11, 11),
             "notice": ("DÉFICITS, INDEMNITES POUR CONGÉS À PAYER ET PROVISIONS NON DÉDUCTIBLES", "N° 2058-C")},
            {"num": "2058_c", "label": "tableau n° 2058-C-SD", "title": "Tableau d'affectation du résultat et renseignements divers",
             "form_pages": (12, 12),
             "notice": ("N° 2058-C", "DÉTERMINATION DES PLUS ET MOINS-VALUES")},
            {"num": "2059_a", "label": "tableau n° 2059-A-SD", "title": "Détermination des plus et moins-values",
             "form_pages": (13, 13),
             "notice": ("DÉTERMINATION DES PLUS ET MOINS-VALUES", "AFFECTATION DES PLUS-VALUES A COURT TERME ET DES PLUS-VALUES DE FUSION OU D'APPORT")},
            {"num": "2059_b", "label": "tableau n° 2059-B-SD", "title": "Suivi des plus-values à court terme et des plus-values de fusion ou d'apport",
             "form_pages": (14, 14),
             "notice": ("AFFECTATION DES PLUS-VALUES A COURT TERME ET DES PLUS-VALUES DE FUSION OU D'APPORT", "SUIVI DES MOINS-VALUES À LONG TERME")},
            {"num": "2059_c", "label": "tableau n° 2059-C-SD", "title": "Suivi des moins-values à long terme",
             "form_pages": (15, 15),
             "notice": ("SUIVI DES MOINS-VALUES À LONG TERME", "RÉSERVE SPÉCIALE DES PLUS-VALUES À LONG TERME - RÉSERVE SPÉCIALE DES PROVISIONS POUR FLUCTUATION DES COURS N° 2059-D")},
            {"num": "2059_d", "label": "tableau n° 2059-D-SD", "title": "Réserve spéciale des plus-values à long terme, réserve spéciale des provisions pour fluctuation des cours",
             "form_pages": (16, 16),
             "notice": ("RÉSERVE SPÉCIALE DES PLUS-VALUES À LONG TERME - RÉSERVE SPÉCIALE DES PROVISIONS POUR FLUCTUATION DES COURS N° 2059-D", "DÉTERMINATION DES EFFECTIFS ET DE LA VALEUR AJOUTÉE")},
            {"num": "2059_e", "label": "tableau n° 2059-E-SD", "title": "Détermination des effectifs et de la valeur ajoutée",
             "form_pages": (17, 17),
             "notice": ("DÉTERMINATION DES EFFECTIFS ET DE LA VALEUR AJOUTÉE", "COMPOSITION DU CAPITAL SOCIAL")},
            {"num": "2059_f", "label": "tableau n° 2059-F-SD", "title": "Composition du capital social",
             "form_pages": (18, 18),
             "notice": ("COMPOSITION DU CAPITAL SOCIAL", "FILIALES ET PARTICIPATIONS")},
            {"num": "2059_g", "label": "tableau n° 2059-G-SD", "title": "Filiales et participations",
             "form_pages": (19, 19),
             "notice": ("FILIALES ET PARTICIPATIONS", "RÉDUCTIONS ET CRÉDITS D'IMPÔT DE L'EXERCICE")},
        ],
    },
    {
        "dir": "dgfip/3310_a_sd/2026",
        "module": "A3310_2026",
        "name": "3310-A-SD",
        "title": "Taxes assimilées, annexe à la déclaration n° 3310-CA3-SD",
        "year": 2026,
        "cerfa": "10960*36",
        "retrieved": "2026-12-12",
        "notice_no": "50449#29",
        "form": "3310-a-sd_5392",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/3310-a-sd/2026/3310-a-sd_5392.pdf",
        "notice": "3310-ca3-sd_5426",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/3310-ca3-sd/2026/3310-ca3-sd_5426.pdf",
        "parts": [
            # The annex has no notice of its own: section VI of the notice of the CA3.
            {"num": "taxes", "label": "taxes assimilées", "title": "Décompte des taxes assimilées",
             "form": ("MODALITÉS DE DÉCLARATION ET DE PAIEMENT (voir notice 3310-NOT)", None),
             "notice": ("VI. ANNEXE N° 3310 A À LA DÉCLARATION N°3310-CA3", "DROIT À L’ERREUR")},
        ],
    },
    {
        "dir": "dgfip/3517_s_sd/2026",
        "module": "Ca12_2026",
        "name": "3517-S-SD",
        "title": "Taxe sur la valeur ajoutée et taxes assimilées, régime simplifié (CA12 / CA12E)",
        "year": 2026,
        "cerfa": "11417*27",
        "retrieved": "2026-12-12",
        "notice_no": "51306#18",
        "form": "3517-s-sd_5291",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/3517-s-sd/2026/3517-s-sd_5291.pdf",
        "notice": "3517-s-sd_5424",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/3517-s-sd/2026/3517-s-sd_5424.pdf",
        "parts": [
            {"num": "arrondis", "label": "arrondis", "title": "Les arrondis fiscaux",
             "notice": ("LES ARRONDIS FISCAUX :", "II. CADRE RÉSERVÉ À LA CORRESPONDANCE")},
            # The paragraph of the notice on imports (section I): no line of the CA12 for them.
            {"num": "importations", "label": "importations", "title": "Entreprises réalisant des importations",
             "notice": ("Les entreprises réalisant des importations doivent déposer une déclaration de TVA selon le régime réel normal (CGI, art. 287). Pour plus d’informations,",
                        "Vous avez l’obligation de télédéclarer et télépayer la TVA par transfert de fichier (mode EDI) ou en ligne depuis le site impots.gouv.fr (mode EFI).")},
            {"num": "cadre_i", "label": "cadre I", "title": "TVA brute",
             "form": ("I – TVA BRUTE", "II – TVA DÉDUCTIBLE"),
             "notice": ("CADRE I : TVA BRUTE", "CADRE II : TVA DÉDUCTIBLE")},
            {"num": "cadre_ii", "label": "cadre II", "title": "TVA déductible",
             "form": ("II – TVA DÉDUCTIBLE", "III – TVA NETTE"),
             "notice": ("CADRE II : TVA DÉDUCTIBLE", "CADRE III : TVA NETTE")},
            {"num": "cadre_iii", "label": "cadre III", "title": "TVA nette",
             "form": ("III – TVA NETTE", "IV – DÉCOMPTE DES TAXES ASSIMILÉES"),
             "notice": ("CADRE III : TVA NETTE", "CADRE IV : DÉCOMPTE DES TAXES ASSIMILÉES")},
            {"num": "cadre_iv", "label": "cadre IV", "title": "Décompte des taxes assimilées",
             "form": ("IV – DÉCOMPTE DES TAXES ASSIMILÉES", "V – CONSOMMATEURS D’ÉNERGIE : RÉGULARISATION D’ACCISE SUR LES ÉNERGIES"),
             "notice": ("CADRE IV : DÉCOMPTE DES TAXES ASSIMILÉES", "CADRE V : CONSOMMATEURS D’ÉNERGIE : RÉGULARISATION D’ACCISE SUR LES ÉNERGIES")},
            {"num": "cadre_v", "label": "cadre V", "title": "Consommateurs d'énergie : régularisation d'accise sur les énergies",
             "form": ("V – CONSOMMATEURS D’ÉNERGIE : RÉGULARISATION D’ACCISE SUR LES ÉNERGIES", "VI – RÉCAPITULATION"),
             "notice": ("CADRE V : CONSOMMATEURS D’ÉNERGIE : RÉGULARISATION D’ACCISE SUR LES ÉNERGIES", "CADRE VI : RÉCAPITULATION")},
            {"num": "cadre_vi", "label": "cadre VI", "title": "Récapitulation",
             "form": ("VI – RÉCAPITULATION", "VII – DEMANDE DE REMBOURSEMENT"),
             "notice": ("CADRE VI : RÉCAPITULATION", "CADRE VII : DEMANDE DE REMBOURSEMENT")},
            {"num": "cadre_vii", "label": "cadre VII", "title": "Demande de remboursement",
             "form": ("VII – DEMANDE DE REMBOURSEMENT", "CADRE RÉSERVÉ À L’ADMINISTRATION"),
             "notice": ("CADRE VII : DEMANDE DE REMBOURSEMENT", "DROIT À L’ERREUR")},
        ],
    },
    {
        "dir": "dgfip/3514_sd/2015",
        "module": "Avis3514_2015",
        "name": "3514-SD",
        "title": "Taxe sur la valeur ajoutée et taxes assimilées, régime simplifié, avis d'acompte",
        "year": 2015,
        "cerfa": "11744*10",
        "retrieved": "2026-12-12",
        "form": "3514-sd_741",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/3514-sd/2015/3514-sd_741.pdf",
        "parts": [
            # The avis prints its own notice (page 2).
            {"num": "avis", "label": "avis d'acompte", "title": "Déclaration d'avis d'acompte de TVA",
             "form": ("Vous n’avez pas d’acompte de TVA à payer pendant l’exercice en cours lorsque le montant de la TVA due pour l’exercice précédent,", None)},
        ],
    },
    {
        "dir": "dgfip/3519_sd/2017",
        "module": "Demande3519_2017",
        "name": "3519-SD",
        "title": "Taxe sur la valeur ajoutée et taxes assimilées, demande de remboursement de crédits de taxes",
        "year": 2017,
        "cerfa": "11255*16",
        "retrieved": "2026-12-12",
        "form": "3519-sd_1854",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/3519-sd/2017/3519-sd_1854.pdf",
        "parts": [
            # The form prints its own explanations (page 2).
            {"num": "demande", "label": "demande", "title": "Demande de remboursement",
             "form": ("II. DEMANDE DE REMBOURSEMENT", "CADRE RÉSERVÉ Á L'ADMINISTRATION")},
        ],
    },
    {
        # Prélèvements et retenues à la source sur les revenus de capitaux
        # mobiliers (CGI 117 quater, 125 A; CSS L136-7). The latest notice
        # (2777-NOT-SD, 01-2024, filed by impots.gouv.fr under 2025) is the
        # one published with this form; it predates the 10,6 % CSG line (QI).
        "dir": "dgfip/2777_sd/2026",
        "module": "Rcm2777_2026",
        "name": "2777-SD",
        "title": "Revenus de capitaux mobiliers, prélèvements et retenues à la source",
        "year": 2026,
        "cerfa": "10024*35",
        "retrieved": "2026-12-13",
        "notice_no": "50302#26",
        "form": "2777-sd_5335",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2777-sd/2026/2777-sd_5335.pdf",
        "notice": "2777-sd_5087",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2777-sd/2025/2777-sd_5087.pdf",
        "parts": [
            {"num": "declaration", "label": "déclaration", "title": "Déclaration mensuelle des prélèvements et contributions",
             "form_pages": (1, 4), "notice_pages": (1, 18)},
        ],
    },
    {
        # Déclaration récapitulative des opérations sur valeurs mobilières et
        # revenus de capitaux mobiliers (IFU, CGI 242 ter; CGI ann. III 49 D).
        # Feuillet n° 2561 only (2561 bis: futures, PEA-PME, SCR...; 2561 ter:
        # the beneficiary's copy, 2561_5577).
        "dir": "dgfip/2561/2026",
        "module": "Ifu2561_2026",
        "name": "2561",
        "title": "Déclaration récapitulative des opérations sur valeurs mobilières et revenus de capitaux mobiliers (IFU)",
        "year": 2026,
        "cerfa": "11428*28",
        "retrieved": "2026-12-13",
        "notice_no": "50673#28",
        "form": "2561_5575",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2561/2026/2561_5575.pdf",
        "notice": "2561_5578",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2561/2026/2561_5578.pdf",
        "parts": [
            {"num": "feuillet", "label": "feuillet n° 2561", "title": "Revenus de capitaux mobiliers par bénéficiaire",
             "form_pages": (1, 1), "notice_pages": (1, 5)},
        ],
    },
    {
        # Retenue à la source on sums paid to persons domiciled or established
        # outside France (CGI 182 A, 182 A bis, 182 B, 1671 A). The form prints
        # its own notes (no separate notice); page 4 is printed sideways.
        "dir": "dgfip/2494_sd/2026",
        "module": "Ras2494_2026",
        "name": "2494-SD",
        "title": "Déclaration de la retenue à la source sur certaines sommes payées à des personnes domiciliées ou établies hors de France",
        "year": 2026,
        "cerfa": "10325*31",
        "retrieved": "2026-12-19",
        "form": "2494-sd_5450",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2494-sd/2026/2494-sd_5450.pdf",
        "rotated_pages": (4,),
        "parts": [
            {"num": "declaration", "label": "déclaration", "title": "Déclaration trimestrielle de la retenue à la source",
             "form_pages": (1, 4)},
        ],
    },
    {
        "dir": "dgfip/2572_sd/2026",
        "module": "Solde2572_2026",
        "name": "2572-SD",
        "title": "Impôt sur les sociétés et contributions assimilées, relevé de solde",
        "year": 2026,
        "cerfa": "12404*23",
        "retrieved": "2026-12-12",
        "notice_no": "51017#23",
        "form": "2572-sd_5285",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2572-sd/2026/2572-sd_5285.pdf",
        "notice": "2572-sd_5286",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2572-sd/2026/2572-sd_5286.pdf",
        "parts": [
            # The lines of these PDF files do not come in reading order: one part for the whole form.
            {"num": "releve", "label": "relevé", "title": "Relevé de solde",
             "form": ("2572-SD", None),
             "notice": ("2572-NOT-SD", None)},
        ],
    },
    {
        # Bilan pédagogique et financier of the training providers (C. trav.
        # L6352-11, R6352-22): a form of the ministry of labour, from
        # service-public.gouv.fr (DGEFP), not a DGFiP form.
        "dir": "dgefp/10443/2026",
        "module": "Bpf_2026",
        "name": "10443 (BPF)",
        "title": "Bilan pédagogique et financier retraçant l'activité de dispensateur de formation professionnelle",
        "year": 2026,
        "cerfa": "10443*17",
        "site": "formulaires.service-public.gouv.fr",
        "retrieved": "2026-12-13",
        "notice_no": "50199#17",
        "form": "cerfa-10443_17",
        "form_url": "https://www.formulaires.service-public.gouv.fr/cerfas/10443",
        "notice": "notice-50199_17",
        "notice_url": "https://www.formulaires.service-public.gouv.fr/cerfas/10443/notice/50199",
        "parts": [
            {"num": "cadre_c", "label": "cadre C", "title": "Bilan financier hors taxes : origine des produits de l'organisme",
             "form": ("C. BILAN FINANCIER HORS TAXES : ORIGINE DES PRODUITS DE L’ORGANISME", "D. BILAN FINANCIER HORS TAXES : CHARGES DE L’ORGANISME"),
             "notice": ("Cadres C et D (page 1) - Bilan financier", "Ce cadre vise à connaître le public qui bénéficie des actions de")},
            {"num": "cadre_d", "label": "cadre D", "title": "Bilan financier hors taxes : charges de l'organisme",
             "form": ("D. BILAN FINANCIER HORS TAXES : CHARGES DE L’ORGANISME", "La délégation générale à l'emploi et la formation professionnelle traite vos données à caractère personnel conformément à la loi du 78-17 du 6 janvier 1978 modifiée."),
             "notice": ("Cadre D (page 1) – Bilan financier hors taxes : charges de l’organisme", "Cadre E (page 2) – Personnes dispensant des heures de formation")},
            {"num": "cadre_e", "label": "cadre E", "title": "Personnes dispensant des heures de formation",
             "form": ("E. PERSONNES DISPENSANT DES HEURES DE FORMATION", "F. BILAN PÉDAGOGIQUE : STAGIAIRES BÉNÉFICIANT D’UNE FORMATION DISPENSÉE PAR L’ORGANISME ET APPRENTIS EN FORMATION"),
             "notice": ("Cadre E (page 2) – Personnes dispensant des heures de formation", "Cadre F (page 2) Bilan pédagogique - Stagiaires et apprentis en formation")},
            {"num": "cadre_f", "label": "cadre F", "title": "Bilan pédagogique : stagiaires bénéficiant d'une formation dispensée par l'organisme et apprentis en formation",
             "form": ("F. BILAN PÉDAGOGIQUE : STAGIAIRES BÉNÉFICIANT D’UNE FORMATION DISPENSÉE PAR L’ORGANISME ET APPRENTIS EN FORMATION", "G. BILAN PÉDAGOGIQUE : STAGIAIRES DONT LA FORMATION A ÉTÉ CONFIÉE A"),
             "notice": ("Cadre F (page 2) Bilan pédagogique - Stagiaires et apprentis en formation", "Cadre G. (page 2) – Stagiaires dont la formation a été confiée à votre organisme par un autre organisme de formation")},
            {"num": "cadre_g", "label": "cadre G", "title": "Bilan pédagogique : stagiaires dont la formation a été confiée à votre organisme par un autre organisme de formation",
             "form": ("G. BILAN PÉDAGOGIQUE : STAGIAIRES DONT LA FORMATION A ÉTÉ CONFIÉE A", "H. PERSONNE AYANT LA QUALITÉ DE DIRIGEANT"),
             "notice": ("Cadre G. (page 2) – Stagiaires dont la formation a été confiée à votre organisme par un autre organisme de formation", "Annexe")},
        ],
    },
    {
        "dir": "dgfip/2571_sd/2026",
        "module": "Acompte2571_2026",
        "name": "2571-SD",
        "title": "Impôt sur les sociétés et contributions assimilées, relevé d'acompte",
        "year": 2026,
        "cerfa": "12403*24",
        "retrieved": "2026-12-12",
        "notice_no": "51016#24",
        "form": "2571-sd_5288",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2571-sd/2026/2571-sd_5288.pdf",
        "notice": "2571-sd_5289",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2571-sd/2026/2571-sd_5289.pdf",
        "parts": [
            # The lines of these PDF files do not come in reading order: one part for the whole form.
            {"num": "releve", "label": "relevé", "title": "Relevé d’acompte",
             "form": ("2571-SD", None),
             "notice": ("2571-NOT-SD", None)},
        ],
    },
    {
        "dir": "dgfip/1330_cvae_sd/2026",
        "module": "Cvae1330_2026",
        "name": "1330-CVAE-SD",
        "title": "Cotisation sur la valeur ajoutée des entreprises, déclaration de la valeur ajoutée et des effectifs salariés",
        "year": 2026,
        "cerfa": "14030*14",
        "retrieved": "2026-12-12",
        "notice_no": "51409#14",
        "form": "1330-cvae-sd_5407",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1330-cvae-sd/2026/1330-cvae-sd_5407.pdf",
        "notice": "1330-cvae-sd_5410",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1330-cvae-sd/2026/1330-cvae-sd_5410.pdf",
        "parts": [
            # The lines of these PDF files do not come in reading order: one part for the whole form.
            {"num": "declaration", "label": "déclaration", "title": "Valeur ajoutée et effectifs salariés",
             "form": ("1330-CVAE-SD", None),
             "notice": ("1330-CVAE-NOT-SD", None)},
        ],
    },
    {
        "dir": "dgfip/1329_ac_sd/2026",
        "module": "Cvae1329ac_2026",
        "name": "1329-AC-SD",
        "title": "Cotisation sur la valeur ajoutée des entreprises, relevé d'acompte",
        "year": 2026,
        "cerfa": "14044*17",
        "retrieved": "2026-12-12",
        "notice_no": "51533#16",
        "form": "1329-ac-sd_5491",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1329-ac-sd/2026/1329-ac-sd_5491.pdf",
        "notice": "1329-ac-sd_5492",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1329-ac-sd/2026/1329-ac-sd_5492.pdf",
        "parts": [
            # The lines of these PDF files do not come in reading order: one part for the whole form.
            {"num": "releve", "label": "relevé", "title": "Relevé d’acompte",
             "form": ("DIRECTION GÉNÉRALE DES FINANCES PUBLIQUES", None),
             "notice": ("DIRECTION GÉNÉRALE DES FINANCES PUBLIQUES", None)},
        ],
    },
    {
        "dir": "dgfip/1329_ac_sd/2025",
        "module": "Cvae1329ac_2025",
        "name": "1329-AC-SD",
        "title": "Cotisation sur la valeur ajoutée des entreprises, relevé d'acompte",
        "year": 2025,
        "cerfa": "14044*16",
        "retrieved": "2026-12-13",
        "notice_no": "51533#15",
        "form": "1329-ac-sd_5113",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1329-ac-sd/2025/1329-ac-sd_5113.pdf",
        "notice": "1329-ac-sd_5114",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1329-ac-sd/2025/1329-ac-sd_5114.pdf",
        "parts": [
            # The lines of these PDF files do not come in reading order: one part for the whole form.
            {"num": "releve", "label": "relevé", "title": "Relevé d’acompte",
             "form": ("DIRECTION GÉNÉRALE DES FINANCES PUBLIQUES", None),
             "notice": ("N° 1329-AC-NOT", None)},
        ],
    },
    {
        "dir": "dgfip/2039_sd/2027",
        "module": "Rad2039_2027",
        "name": "2039-SD",
        "title": "Impôt sur les sociétés, report en arrière des déficits",
        "year": 2027,
        "cerfa": "14471*16",
        "retrieved": "2026-12-13",
        "notice_no": "51546#16",
        "form": "2039-sd_5623",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2039-sd/2027/2039-sd_5623.pdf",
        "notice": "2039-sd_5624",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2039-sd/2027/2039-sd_5624.pdf",
        "parts": [
            # Two pages of form, two of notice: one part for the whole form.
            {"num": "declaration", "label": "déclaration", "title": "Report en arrière des déficits",
             "form": ("cerfa", None),
             "notice": ("cerfa", None)},
        ],
    },
    {
        "dir": "dgfip/1329_def/2025",
        "module": "Cvae1329def_2025",
        "name": "1329-DEF",
        "title": "Cotisation sur la valeur ajoutée des entreprises, déclaration de liquidation et de régularisation",
        "year": 2025,
        "cerfa": "14357*16",
        "retrieved": "2026-12-12",
        "notice_no": "51516#16",
        "form": "1329-def_5225",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1329-def/2026/1329-def_5225.pdf",
        "notice": "1329-def_5417",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1329-def/2026/1329-def_5417.pdf",
        "parts": [
            # The lines of these PDF files do not come in reading order: one part for the whole form.
            {"num": "declaration", "label": "déclaration", "title": "Liquidation et régularisation",
             "form": ("N° 1329-DEF", None),
             "notice": ("DIRECTION GÉNÉRALE DES FINANCES PUBLIQUES", None)},
        ],
    },
    {
        "dir": "dgfip/1447_c_sd/2026",
        "module": "Cfe1447c_2026",
        "name": "1447-C-SD",
        "title": "Cotisation foncière des entreprises, déclaration initiale",
        "year": 2026,
        "cerfa": "14187*17",
        "retrieved": "2026-12-12",
        "notice_no": "51447#16",
        "form": "1447-c-sd_5568",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1447-c-sd/2026/1447-c-sd_5568.pdf",
        "notice": "1447-c-sd_5570",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1447-c-sd/2026/1447-c-sd_5570.pdf",
        "parts": [
            # The lines of these PDF files do not come in reading order: one part for the whole form.
            {"num": "declaration", "label": "déclaration", "title": "Déclaration initiale",
             "form": ("N° 14187*17", None),
             "notice": ("N° 1447-C-NOT-SD", None)},
        ],
    },
    {
        "dir": "dgfip/1447_m_sd/2026",
        "module": "Cfe1447m_2026",
        "name": "1447-M-SD",
        "title": "Cotisation foncière des entreprises 2027, déclaration modificative",
        "year": 2026,
        "cerfa": "14031*16",
        "retrieved": "2026-12-12",
        "notice_no": "51410#16",
        "form": "1447-m-sd_5427",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1447-m-sd/2026/1447-m-sd_5427.pdf",
        "notice": "1447-m-sd_5439",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/1447-m-sd/2026/1447-m-sd_5439.pdf",
        "parts": [
            # The lines of these PDF files do not come in reading order: one part for the whole form.
            {"num": "declaration", "label": "déclaration", "title": "Déclaration modificative",
             "form": ("N° 14031*16", None),
             "notice": ("N° 1447-M-NOT-SD", None)},
        ],
    },
    {
        "dir": "dgfip/2502_sd/2026",
        "module": "Ts2502_2026",
        "name": "2502-SD",
        "title": "Taxe sur les salaires, déclaration annuelle de liquidation et de régularisation",
        "year": 2026,
        "cerfa": "11824*26",
        "retrieved": "2026-12-12",
        "notice_no": "50937#25",
        "form": "2502-sd_5581",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2502-sd/2026/2502-sd_5581.pdf",
        "notice": "2502-sd_5582",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2502-sd/2026/2502-sd_5582.pdf",
        "parts": [
            # The lines of these PDF files do not come in reading order: one part for the whole form.
            {"num": "declaration", "label": "déclaration", "title": "Liquidation et régularisation",
             "form": ("Adresse du service des impôts dont dépend", None),
             "notice": ("N° 2502-NOT-SD", None)},
        ],
    },
    {
        # État des honoraires, vacations, commissions... (DAS2, CGI 240 and
        # 241): the form DAS2-T-SD prints its own remarks (page 1), the same
        # as the feuillet 2460-2-SD and the notice 2460-NOT-SD print for the
        # employers who file the 2460. Millésime = year of the payments.
        "dir": "dgfip/das2_t_sd/2026",
        "module": "Das2_2026",
        "name": "DAS2-T-SD",
        "title": "État des honoraires, vacations, commissions, courtages, ristournes et jetons de présence, droits d'auteur et d'inventeur payés pendant l'année 2026",
        "year": 2026,
        "cerfa": "10144*31",
        "retrieved": "2026-12-14",
        "form": "das2_5607",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/das2/2026/das2_5607.pdf",
        "parts": [
            {"num": "etat", "label": "état", "title": "État des sommes versées et remarques",
             "form_pages": (1, 2)},
        ],
    },
]


# Forms of the IS a company files beside its return; each PDF prints its own notice.
SOURCES += [
    {
        # Relevé des frais généraux (CGI 54 quater; CGI ann. IV 4 J): the form
        # (page 1) and its notice n° 50497#10 (page 2) are one PDF.
        "dir": "dgfip/2067_sd/2026",
        "module": "Releve2067_2026",
        "name": "2067-SD",
        "title": "Relevé de frais généraux",
        "year": 2026,
        "cerfa": "11093*27",
        "retrieved": "2026-12-14",
        "notice_no": "50497#10",
        "form": "2067-sd_5360",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2067-sd/2026/2067-sd_5360.pdf",
        "notice": "2067-sd_5360",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2067-sd/2026/2067-sd_5360.pdf",
        "parts": [
            {"num": "releve", "label": "relevé", "title": "Relevé de frais généraux",
             "form_pages": (1, 1), "notice_pages": (2, 2)},
        ],
    },
    {
        # Demande de remboursement, transfert et reversement de crédits
        # d'impôt, de créances et de réductions d'impôt: cadres I to V (pages 1
        # and 2), the precisions of the cadres (page 3), one PDF.
        "dir": "dgfip/2573_sd/2026",
        "module": "Remb2573_2026",
        "name": "2573-SD",
        "title": "Impôt sur les sociétés et contributions assimilées, demande de remboursement, transfert et reversement de crédits d'impôt, de créances et de réductions d'impôt",
        "year": 2026,
        "cerfa": "12486*18",
        "retrieved": "2026-12-14",
        "notice_no": "2573-SD, page 3 du formulaire",
        "form": "2573-sd_5287",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2573-sd/2026/2573-sd_5287.pdf",
        "notice": "2573-sd_5287",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2573-sd/2026/2573-sd_5287.pdf",
        "parts": [
            # The lines of the PDF do not come in reading order: one part for the whole form.
            {"num": "demande", "label": "demande", "title": "Demande de remboursement, transfert et reversement de créances",
             "form_pages": (1, 2), "notice_pages": (3, 3)},
        ],
    },
    {
        # Réductions et crédits d'impôt (CGI ann. III 49 septies Q): the form
        # (pages 1 and 2), its news and information (page 3), the annexe III
        # of the mécénat (page 4).
        "dir": "dgfip/2069_rci_sd/2026",
        "module": "Rci2069_2026",
        "name": "2069-RCI-SD",
        "title": "Réductions et crédits d'impôt",
        "year": 2026,
        "cerfa": "15252*12",
        "retrieved": "2026-12-14",
        "notice_no": "2069-RCI-SD, page 3 du formulaire",
        "form": "2069-rci-sd_5302",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2069-rci-sd/2026/2069-rci-sd_5302.pdf",
        "notice": "2069-rci-sd_5302",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2069-rci-sd/2026/2069-rci-sd_5302.pdf",
        "parts": [
            {"num": "credits", "label": "cadres I et II", "title": "Réductions et crédits d'impôt",
             "form_pages": (1, 2), "notice_pages": (3, 3)},
            {"num": "mecenat", "label": "annexe, cadre III", "title": "Mécénat, liste des bénéficiaires finaux",
             "form_pages": (4, 4)},
        ],
    },
    {
        # Crédits d'impôt pour dépenses de recherche (CGI 244 quater B and B
        # bis), dépenses exposées en 2025: the form (7 pages, cerfa
        # 11081*28) and its notice 2069-A-NOT-SD (14 pages), two PDFs.
        "dir": "dgfip/2069_a_sd/2026",
        "module": "Cir2069a_2026",
        "name": "2069-A-SD",
        "title": "Crédits d'impôt pour dépenses de recherche : crédit d'impôt recherche (article 244 quater B du CGI) et crédit d'impôt en faveur de la recherche collaborative (article 244 quater B bis du CGI)",
        "year": 2026,
        "cerfa": "11081*28",
        "retrieved": "2026-12-19",
        "notice_no": "50489#28",
        "form": "2069-a-sd_5266",
        "form_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2069-a-sd/2026/2069-a-sd_5266.pdf",
        "notice": "2069-a-sd_5270",
        "notice_url": "https://www.impots.gouv.fr/sites/default/files/formulaires/2069-a-sd/2026/2069-a-sd_5270.pdf",
        "parts": [
            {"num": "credits", "label": "cadres I à VIII", "title": "Crédits d'impôt pour dépenses de recherche, de collection et d'innovation, et en faveur de la recherche collaborative",
             "form_pages": (1, 7), "notice_pages": (1, 14)},
        ],
    },
]


def _millesime(of, notice_ends=None, **changes):
    """Another millésime of the form of SOURCES held in `of`: its entry, with what differs
    (notice_ends: {part: first line after its notice}, where the notice goes on otherwise)."""
    src = dict(next(s for s in SOURCES if s["dir"] == of))
    src.update(changes)
    if notice_ends:
        src["parts"] = [dict(p, notice=(p["notice"][0], notice_ends[p["num"]])) if p["num"] in notice_ends else p
                        for p in src["parts"]]
    return src


# The millésimes before the ones above, for the returns of the previous year.
_IMPOTS = "https://www.impots.gouv.fr/sites/default/files/formulaires/"
SOURCES += [
    _millesime("dgfip/3310_ca3_sd/2026", dir="dgfip/3310_ca3_sd/2025", module="Ca3_2025", year=2025,
               cerfa="10963*30", retrieved="2026-12-13", notice_no="50449#28",
               form="3310-ca3-sd_4931", form_url=_IMPOTS + "3310-ca3-sd/2025/3310-ca3-sd_4931.pdf",
               notice="3310-ca3-sd_5047", notice_url=_IMPOTS + "3310-ca3-sd/2025/3310-ca3-sd_5047.pdf"),
    _millesime("dgfip/3310_a_sd/2026", dir="dgfip/3310_a_sd/2025", module="A3310_2025", year=2025,
               cerfa="10960*35", retrieved="2026-12-13", notice_no="50449#28",
               form="3310-a-sd_4932", form_url=_IMPOTS + "3310-a-sd/2025/3310-a-sd_4932.pdf",
               notice="3310-ca3-sd_5047", notice_url=_IMPOTS + "3310-ca3-sd/2025/3310-ca3-sd_5047.pdf",
               notice_ends={"taxes": "VII. ANNEXE N° 3310-TIC À LA DÉCLARATION N°3310-CA3"}),
    _millesime("dgfip/3517_s_sd/2026", dir="dgfip/3517_s_sd/2025", module="Ca12_2025", year=2025,
               cerfa="11417*26", retrieved="2026-12-13", notice_no="51306#17",
               form="3517-s-sd_4911", form_url=_IMPOTS + "3517-s-sd/2025/3517-s-sd_4911.pdf",
               notice="3517-s-sd_4980", notice_url=_IMPOTS + "3517-s-sd/2025/3517-s-sd_4980.pdf",
               notice_ends={"cadre_vii": "V. ANNEXE N° 3310-TIC À LA DÉCLARATION N° 3517-S CA12/CA12E"}),
    _millesime("dgfip/2065_sd/2026", dir="dgfip/2065_sd/2025", module="F2065_2025", year=2025,
               cerfa="11084*26", retrieved="2026-12-13",
               form="2065-sd_4994", form_url=_IMPOTS + "2065-sd/2025/2065-sd_4994.pdf",
               notice="2065-sd_4994", notice_url=_IMPOTS + "2065-sd/2025/2065-sd_4994.pdf"),
    _millesime("dgfip/2571_sd/2026", dir="dgfip/2571_sd/2025", module="Acompte2571_2025", year=2025,
               cerfa="12403*23", retrieved="2026-12-13", notice_no="51016#23",
               form="2571-sd_5223", form_url=_IMPOTS + "2571-sd/2025/2571-sd_5223.pdf",
               notice="2571-sd_5224", notice_url=_IMPOTS + "2571-sd/2025/2571-sd_5224.pdf"),
    _millesime("dgfip/2572_sd/2026", dir="dgfip/2572_sd/2025", module="Solde2572_2025", year=2025,
               cerfa="12404*22", retrieved="2026-12-13", notice_no="51017#22",
               form="2572-sd_4905", form_url=_IMPOTS + "2572-sd/2025/2572-sd_4905.pdf",
               notice="2572-sd_4906", notice_url=_IMPOTS + "2572-sd/2025/2572-sd_4906.pdf"),
    _millesime("dgfip/2050_liasse/2026", dir="dgfip/2050_liasse/2025", module="F2050_2025", year=2025,
               cerfa="15949*07", retrieved="2026-12-13", notice_no="50446#27",
               form="2050-liasse_5013", form_url=_IMPOTS + "2050-liasse/2025/2050-liasse_5013.pdf",
               notice="2032-not-sd_5014", notice_url=_IMPOTS + "2032-not-sd/2025/2032-not-sd_5014.pdf"),
    _millesime("dgfip/2033_sd/2026", dir="dgfip/2033_sd/2025", module="F2033_2025", year=2025,
               cerfa="15948*07", retrieved="2026-12-13", notice_no="50448#27",
               form="2033-sd_5015", form_url=_IMPOTS + "2033-sd/2025/2033-sd_5015.pdf",
               notice="2033-sd_5016", notice_url=_IMPOTS + "2033-sd/2025/2033-sd_5016.pdf"),
    _millesime("dgfip/1447_c_sd/2026", dir="dgfip/1447_c_sd/2025", module="Cfe1447c_2025", year=2025,
               cerfa="14187*16", retrieved="2026-12-13", notice_no="51447#15",
               form="1447-c-sd_5226", form_url=_IMPOTS + "1447-c-sd/2025/1447-c-sd_5226.pdf",
               notice="1447-c-sd_5228", notice_url=_IMPOTS + "1447-c-sd/2025/1447-c-sd_5228.pdf",
               parts=[{"num": "declaration", "label": "déclaration", "title": "Déclaration initiale",
                       "form": ("N° 14187*16", None), "notice": ("N° 1447 C-NOT-SD", None)}]),
    _millesime("dgfip/1447_m_sd/2026", dir="dgfip/1447_m_sd/2025", module="Cfe1447m_2025", year=2025,
               title="Cotisation foncière des entreprises 2026, déclaration modificative",
               cerfa="14031*15", retrieved="2026-12-13", notice_no="51410#15",
               form="1447-m-sd_5066", form_url=_IMPOTS + "1447-m-sd/2025/1447-m-sd_5066.pdf",
               notice="1447-m-sd_5078", notice_url=_IMPOTS + "1447-m-sd/2025/1447-m-sd_5078.pdf",
               parts=[{"num": "declaration", "label": "déclaration", "title": "Déclaration modificative",
                       "form": ("N° 14031*15", None), "notice": ("N° 1447-M-NOT-SD", None)}]),
    _millesime("dgfip/1330_cvae_sd/2026", dir="dgfip/1330_cvae_sd/2025", module="Cvae1330_2025", year=2025,
               cerfa="14030*14", retrieved="2026-12-13", notice_no="51409#13",
               form="1330-cvae-sd_5053", form_url=_IMPOTS + "1330-cvae-sd/2025/1330-cvae-sd_5053.pdf",
               notice="1330-cvae-sd_5056", notice_url=_IMPOTS + "1330-cvae-sd/2025/1330-cvae-sd_5056.pdf"),
    _millesime("dgfip/2502_sd/2026", dir="dgfip/2502_sd/2025", module="Ts2502_2025", year=2025,
               cerfa="11824*25", retrieved="2026-12-13", notice_no="50937#24",
               form="2502-sd_5240", form_url=_IMPOTS + "2502-sd/2025/2502-sd_5240.pdf",
               notice="2502-sd_5241", notice_url=_IMPOTS + "2502-sd/2025/2502-sd_5241.pdf"),
    _millesime("dgfip/das2_t_sd/2026", dir="dgfip/das2_t_sd/2025", module="Das2_2025", year=2025,
               title="État des honoraires, vacations, commissions, courtages, ristournes et jetons de présence, droits d'auteur et d'inventeur payés pendant l'année 2025",
               cerfa="10144*30", retrieved="2026-12-14",
               form="das2_5236", form_url=_IMPOTS + "das2/2025/das2_5236.pdf"),
    # The CVAE of 2024, filed in 2025.
    _millesime("dgfip/1329_def/2025", dir="dgfip/1329_def/2024", module="Cvae1329def_2024", year=2024,
               cerfa="14357*15", retrieved="2026-12-13", notice_no="51516#15",
               form="1329-def_5085", form_url=_IMPOTS + "1329-def/2025/1329-def_5085.pdf",
               notice="1329-def_5086", notice_url=_IMPOTS + "1329-def/2025/1329-def_5086.pdf"),
    # The instalments of the CVAE of 2024 and the taxe sur les salaires of 2024: the oldest
    # millésimes impots.gouv.fr still serves (its pages of the forms list 2024 to 2026).
    _millesime("dgfip/1329_ac_sd/2025", dir="dgfip/1329_ac_sd/2024", module="Cvae1329ac_2024", year=2024,
               cerfa="14044*15", retrieved="2026-12-30", notice_no="51533#14",
               form="1329-ac-sd_4742", form_url=_IMPOTS + "1329-ac-sd/2024/1329-ac-sd_4742.pdf",
               notice="1329-ac-sd_4728", notice_url=_IMPOTS + "1329-ac-sd/2024/1329-ac-sd_4728.pdf"),
    _millesime("dgfip/2502_sd/2026", dir="dgfip/2502_sd/2024", module="Ts2502_2024", year=2024,
               cerfa="11824*24", retrieved="2026-12-30", notice_no="50937#23",
               form="2502-sd_4866", form_url=_IMPOTS + "2502-sd/2024/2502-sd_4866.pdf",
               notice="2502-sd_4867", notice_url=_IMPOTS + "2502-sd/2024/2502-sd_4867.pdf"),
]

FILL = re.compile(r"^[….·\s]*$")
PAGE_NUMBER = re.compile(r"^\d+/\d+$")


def read_lines(name):
    path = os.path.join(IMPOTS_DIR, "lines", name + ".tsv")
    if not os.path.exists(path):
        sys.exit(f"{path} missing: put the PDF in {IMPOTS_DIR}/pdf and run ANC_DIR={IMPOTS_DIR} law-tools/sync/anc_lines.sh")
    return read_tsv(path)


def unrotate(lines, rotated):
    """The pages of `rotated` printed sideways (2494-SD, page 4: the PDF gives one
    line per word, bottom to top): their words joined back into lines, read from
    left to right as the page is turned, a cell where the gap between two words
    is wide. Other pages are kept as they are."""
    if not rotated:
        return lines
    out, groups = [], {}
    for ln in lines:
        if ln.page in rotated:
            groups.setdefault((ln.page, round(ln.x0)), []).append(ln)
        else:
            out.append(ln)
    for (page, x), words in groups.items():
        words.sort(key=lambda w: -w.bottom)
        runs = [[words[0]]]
        for w in words[1:]:
            if runs[-1][-1].top - w.bottom > 6:
                runs.append([w])
            else:
                runs[-1].append(w)
        for run in runs:
            text = " ".join(w.text for w in run)
            # Turned a quarter: the column becomes the row, the height the position along it.
            out.append(Line(page, run[0].cls, run[0].bold, run[0].size, 1000 - run[0].bottom, x,
                                   1000 - run[-1].top, x + 8, text))
    return out


def between(lines, start, end, what):
    """The lines from the one that reads `start` to the one before `end` (the end of the file when None)."""
    texts = [ln.text for ln in lines]
    if texts.count(start) != 1:
        sys.exit(f"{what}: {start!r} found {texts.count(start)} times")
    i = texts.index(start)
    j = len(lines)
    if end is not None:
        if texts.count(end) != 1:
            sys.exit(f"{what}: {end!r} found {texts.count(end)} times")
        j = texts.index(end)
    if j <= i:
        sys.exit(f"{what}: {end!r} comes before {start!r}")
    return lines[i:j]


def on_pages(lines, span):
    """The lines of the pages span[0] to span[1]: a table that fills its page, a notice printed after its form."""
    return [ln for ln in lines if span[0] <= ln.page <= span[1]]


def form_rows(lines):
    """The form as printed: one row per line of the page (cells left to right,
    " | " between them), without the dotted fields to fill."""
    rows = []
    for ln in sorted(lines, key=lambda ln: (ln.page, ln.top, ln.x0)):
        if FILL.match(ln.text):
            continue
        if rows and rows[-1][0].page == ln.page and abs(rows[-1][0].top - ln.top) < 3:
            rows[-1].append(ln)
        else:
            rows.append([ln])
    out = []
    for r in rows:
        cells = []
        for ln in sorted(r, key=lambda ln: ln.x0):
            # A line number set apart from its label ("08", "Taux normal 20 %") belongs with it.
            if cells and re.fullmatch(r"[0-9A-Z]{1,3}", cells[-1][1]) and ln.x0 - cells[-1][0] < 40:
                cells[-1] = (cells[-1][0], cells[-1][1] + " " + ln.text)
            else:
                cells.append((ln.x1, ln.text))
        out.append(" | ".join(c for _, c in cells))
    return "\n\n".join(out)


def notice_text(lines, right):
    """The notice: its titles (bold in the PDF) in bold, then its paragraphs."""
    out, run = [], []
    lines = [ln for ln in lines if not PAGE_NUMBER.match(ln.text)]
    for ln in lines + [None]:
        if ln is not None and not ln.bold:
            run.append(ln)
            continue
        if run:
            out.append(normes.wrap(normes.blocks(run, right)))
            run = []
        if ln is not None:
            out.append(f"**{ln.text}**")
    return "\n\n".join(out)


def pages(lines):
    ps = sorted({ln.page for ln in lines})
    return f"page {ps[0]}" if len(ps) == 1 else f"pages {ps[0]} à {ps[-1]}"


def plan():
    """{path: text} of every file sync writes, and {.catala_fr path: text it must quote}."""
    out, quotes = {}, {}
    top = ["# Formulaires", "", "Tax forms of the DGFiP, one folder per form and millésime, one file per",
           "part (cadre). Written by `python3 -I law-tools/sync/formulaires.py sync`: do not edit.", "",
           "## Coverage", "",
           "[COVERAGE.md](COVERAGE.md) lists, for every form, millésime and part, the boxes",
           "printed on the form and whether the Catala of the part computes or describes them",
           "(`formulaires.py coverage` writes it, `formulaires.py check` fails when it is stale).", "",
           "- **A box** is a code or a number printed in the rows of the form (the section",
           "  \"Formulaire\" of the part) that names a place to fill: a whole cell (`FA`, `210`,",
           "  `I-A01`, `0207`, two codes in one cell as `2TS AZ`), or the number that starts a",
           "  line (`08 Taux normal 20 %`, `A1 Ventes`). Not boxes: years, amounts, two capitals",
           "  that are a French word or an acronym (`DE`, `IS`, `PV`...), Roman numerals of the",
           "  totals (`(II)`, `VI`), the box of another form printed beside (2561: `2TS`, of the",
           "  2042). In a row that holds a line code, the 4-digit code of the same line (CA3:",
           "  `08 ... | 0207`) or its 2-digit case (2572: `I-A05 ... | 15`) is not counted",
           "  again. Some forms have their own rule (`BOXES` in `law-tools/sync/formulaires.py`): 2039",
           "  numbers its lines 1 to 20 at the end of the row, the BPF letters and numbers its",
           "  lines, 2059-A has lines 13 to 20 under a grid without codes. Forms that print",
           "  no codes (2067, 2573, 2069-RCI) list their boxes by their printed label: the",
           "  columns of 2067 (`colonne 1` to `colonne 10`) and its cadre C, the columns of each",
           "  cadre of 2573 (`I – montant du remboursement demandé`), the lines of 2069-RCI",
           "  (`flotte de vélos`, `crédit d'impôt recherche`). Other forms whose fields carry",
           "  no code (2065, 2059-B to D, 3519) have no box in this count.",
           "- **In Catala** when the code of the part (its `catala` and `catala-metadata`",
           "  blocks, before `### Tests`) names the box: as an identifier (`ligne_fa`,",
           "  `case_08`, `i_a01`, `base_ab`, a constructor `Ligne316`), or in a comment (`#",
           "  Cases FS, FT et FU.`, `# « Total ... | 232 »`), a range `lignes 08 à 5B` naming",
           "  every box between. A box named by its label is covered when a comment holds the",
           "  label, whatever the case (the longest labels first, so that `I – nature de la",
           "  créance` does not count inside a longer label). A box a comment names as an input",
           "  the declarant gives counts: the part then says what goes in it.",
           "", "## Forms", ""]
    for src in SOURCES:
        form = unrotate(read_lines(src["form"]), src.get("rotated_pages", ()))
        # A form without a separate notice (it prints its own) has no "notice" entry.
        notice = read_lines(src["notice"]) if "notice" in src else []
        right = normes.right_margin(notice) if notice else 0
        d = os.path.join(FORMS, src["dir"])
        listing = [f"# Formulaire n° {src['name']}, millésime {src['year']}", "", src["title"] + ".", "",
                   f"- [Formulaire (cerfa n° {src['cerfa']})]({src['form_url']})",
                   ] + ([f"- [Notice (n° {src['notice_no']})]({src['notice_url']})"] if "notice" in src else []) + [""]
        for part in src["parts"]:
            sections, where = [], []
            if "form" in part or "form_pages" in part:
                fl = on_pages(form, part["form_pages"]) if "form_pages" in part else between(form, *part["form"], f"{src['form']} {part['num']}")
                sections.append(("Formulaire", form_rows(fl)))
                where.append(f"{src['form']}.pdf, {pages(fl)}")
            # A table the notice does not comment has its form only.
            if "notice" in part or "notice_pages" in part:
                nl = on_pages(notice, part["notice_pages"]) if "notice_pages" in part else between(notice, *part["notice"], f"{src['notice']} {part['num']}")
                sections.append(("Notice", notice_text(nl, right)))
                where.append(f"{src['notice']}.pdf, {pages(nl)}")
            base = os.path.join(d, f"article_{part['num']}")
            head = [f"## Formulaire n° {src['name']} {src['year']}, {part['label']} : {part['title']}", "",
                    f"_Cerfa n° {src['cerfa']}{', notice n° ' + src['notice_no'] if 'notice' in src else ''}, {src.get('site', 'impots.gouv.fr')}, retrieved {src['retrieved']}: {'; '.join(where)}._", ""]
            body = "\n\n".join(f"### {name}\n\n{text}" for name, text in sections)
            if os.path.exists(base + ".catala_fr"):
                # The source line (form, notice, date) and the text of each section.
                quotes[base + ".catala_fr"] = "\n\n".join([head[2]] + [text for _, text in sections])
                m = re.match(r"^> Module (\S+)", open(base + ".catala_fr").readline())
                listing.append(f"- [{part['title']}](article_{part['num']}.catala_fr): in Catala, module {m.group(1) if m else '?'}")
            else:
                out[base + ".md"] = "\n".join(head) + "\n" + body + "\n"
                listing.append(f"- [{part['title']}](article_{part['num']}.md)")
        out[os.path.join(d, "README.md")] = "\n".join(listing) + "\n"
        top.append(f"- [Formulaire n° {src['name']}, millésime {src['year']}]({src['dir']}/README.md)")
    out[os.path.join(FORMS, "README.md")] = "\n".join(top) + "\n"
    return out, quotes


# Coverage: the boxes printed on each part, and those its Catala computes or describes.
#
# A box is a code or a number printed in the rows of the form (the "### Formulaire"
# section) that names a place to fill: a whole cell ("FA", "210", "I-A01", "0207"),
# or the number that starts a line ("08 Taux normal 20 %", "A1 Ventes"). Not boxes:
# years, words of two capitals that are French words or acronyms (STOP), Roman
# numerals in parentheses ("(II)", the totals I, II... of a table). In a row that
# holds a line code, a code of 4 digits (CA3) or of 2 digits (2572) is the same box
# under its other number (SECONDARY) and is not counted twice. BOXES overrides
# the rule for a form ("dgfip/2039_sd") or one of its parts ("dgfip/2050_liasse:2059_a"):
# "cell" and "lead" patterns (group 1 is the code), or an explicit "codes" list.
#
# A box is covered when the Catala code of the part (its catala and catala-metadata
# blocks, before "### Tests") names it: as an identifier (`ligne_fa`, `case_08`,
# `i_a01`, a constructor `Ligne316`), or in a comment ("# Cases FS, FT et FU.",
# "# « Total ... | 232 »"), a range "lignes 08 à 5B" naming every box between.
STOP = {"DE", "LA", "LE", "DU", "ET", "EN", "AU", "UN", "OU", "IS", "IR", "NO", "SI", "SA", "CE", "SE",
        "NE", "UE", "HT", "SD", "NB", "OK", "PV", "MO", "CA", "II", "III", "VI", "VII", "VIII"}
BOX_CELL = re.compile(r"^(?:[IVX]+-[A-Z]\d{2}|[A-Z]{1,2}\d{1,3}[A-Z]?|\d{2,4}[A-Z]?|[A-Z]{2}|\d[A-Z])$")
BOX_LEAD = re.compile(r"^(\d{2}[A-Z]?|\d[A-Z]|[A-Z]\d|[A-Z]{2}|[IVX]+-[A-Z]\d{2}) (?=[A-Za-zÀ-ÿ(«])")
SECONDARY = {"default": re.compile(r"^\d{4}$"), "dgfip/2572_sd": re.compile(r"^\d{2}$")}
BOXES = {
    # Lines 1 to 20, numbered at the end of their row.
    "dgfip/2039_sd": {"cell": re.compile(r"^(\d{1,2})$")},
    # Codes of three letters (AAC, AAI, AAE) besides those of two.
    "dgfip/2777_sd": {"token": re.compile(r"^A[A-Z]{2}$")},
    # Lines a to h and 1 to 13 of the BPF, a box drawn after each.
    "dgefp/10443": {"cell": re.compile(r"^([a-z]|\d{1,2}) *└"), "lead": None},
    # A grid of rows 1 to 12 and columns 1 to 11 without codes; lines 13 to 20 below it.
    "dgfip/2050_liasse:2059_a": {"codes": ["13", "14", "15", "16", "17", "18", "19", "20"]},
    # Forms that print no codes: their boxes, named by their printed label.
    "dgfip/2067_sd": {"codes": [f"colonne {i}" for i in range(1, 11)] + [
        "total des dépenses de l'exercice", "total des dépenses de l'exercice précédent",
        "bénéfices imposables de l'exercice", "bénéfices imposables de l'exercice précédent"]},
    "dgfip/2573_sd": {"codes": [
        "I – nature de la créance", "I – année d'origine de la créance", "I – nature de la procédure",
        "I – date d'ouverture de la procédure", "I – montant de l'intérêt légal",
        "I – montant du remboursement demandé", "I – motif de la demande", "I – typologie d'impôt ou taxe",
        "I – montant à utiliser", "I – date de l'échéance",
        "II – SIREN de la société tête de groupe",
        "II – date de clôture de l'exercice de détermination de la créance", "II – date de cession de la créance",
        "II – SIREN de la société à l'origine de la créance", "II – montant de la cession",
        "III – SIREN de la société absorbante", "III – nature du crédit", "III – date de clôture de l'exercice",
        "III – date du transfert de la créance", "III – SIREN de la société à l'origine de la créance",
        "III – montant du transfert",
        "IV – nature du crédit", "IV – date de clôture de l'exercice", "IV – date du transfert de la créance",
        "IV – montant du reversement", "IV – intérêt de retard"]},
    "dgfip/2069_rci_sd:credits": {"codes": [
        "flotte de vélos", "mécénat", "consentis à des organismes dont le siège est situé au sein de l'Union européenne",
        "versés aux fédérations ou unions d'organismes", "compétitivité et l'emploi", "dont montant préfinancé",
        "rémunérations versées n'excédant pas 2,5 SMIC", "rémunérations éligibles à la majoration",
        "quote-part de crédit d'impôt résultant de la participation",
        "collectivités d'outre-mer et en Nouvelle-Calédonie",
        "logement locatif intermédiaire", "rachat du capital d'une société par ses salariés", "production déléguée",
        "production d'œuvres audiovisuelles", "production exécutive", "spectacles vivants",
        "représentations théâtrales", "rénovation énergétique des bâtiments à usage tertiaire",
        "haute valeur environnementale", "industrie verte", "prêt avance mutation",
        "carburants d'aviation durables", "valeurs mobilières", "investissement en Corse",
        "crédit d'impôt recherche", "dépenses exposées dans des exploitations situées dans les DOM",
        "recherche collaborative", "prêt à taux zéro mobilité", "crédit d'impôt famille", "agriculture biologique",
        "œuvres phonographiques", "métiers d'art", "jeux vidéo", "œuvres musicales", "Éco-PTZ",
        "prêt à taux zéro renforcé", "remplacement temporaire de l'exploitant agricole",
        "outre-mer dans le secteur productif", "outre-mer dans le secteur du logement social"]},
    # CIR and CRC: the boxes are the line numbers (1 to 94, some with a letter) and the
    # codes of the first page.
    "dgfip/2069_a_sd": {"codes": [
        "CX", "DX", "DX1", "DX2", "AZ", "BZ", "KZ", "DZ", "CZ", "EZ", "FZ", "IZ", "GZ", "1", "2", "3a",
        "3b", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15a", "15b", "16a", "16b",
        "17", "18", "19", "20", "21", "22", "23a", "23b", "24", "25", "26a", "26b", "27", "28", "29", "30",
        "31", "32", "33a", "33b", "34a", "34b", "35a", "35b", "36", "37", "38a", "38b", "39a", "39b", "40", "41",
        "42a", "42b", "43", "44", "45a", "45b", "46a", "46b", "47a", "47b", "48", "49", "50", "51", "52", "53a",
        "53b", "54a", "54b", "55", "56", "57", "58", "59", "60", "61", "62", "63a", "63b", "64a", "64b", "65",
        "66", "67", "68", "69", "70", "71", "72", "73", "74", "75", "76a", "76b", "76c", "76d", "77", "78",
        "79a", "79b", "79c", "80a", "80b", "81", "82a", "82b", "83", "84", "85", "86", "87", "88", "89", "90",
        "91a", "91b", "91c", "91d", "92a", "92b", "92c", "92d", "93", "94",
    ]},
    "dgfip/2069_rci_sd:mecenat": {"codes": [
        "nom du bénéficiaire", "adresse du bénéficiaire", "identification du bénéficiaire", "montant des dons",
        "date de versement", "nom de l'intermédiaire", "adresse de l'intermédiaire",
        "identification de l'intermédiaire", "valeur de la contrepartie"]},
    # The declaration prints its boxes without codes.
    "dgfip/2065_sd": {"codes": []},
    # The page number printed before the title.
    "dgfip/2050_liasse:2059_c": {"codes": []},
    "dgfip/2050_liasse:2054_bis": {"codes": []},
    # Its only code is the number of the form; the demande prints no box codes.
    "dgfip/3519_sd": {"codes": []},
}
BOX_WORDS = r"(?:ligne|lignes|case|cases|code|codes|zone|zones|colonne|rubrique|cadre|box)"


def _box_conf(src_dir, num):
    form = src_dir.rsplit("/", 1)[0]
    return BOXES.get(f"{form}:{num}") or BOXES.get(form) or {}, SECONDARY.get(form, SECONDARY["default"])


def form_boxes(rows, conf, secondary):
    """The box codes printed in the rows of a part, in the order of the form."""
    if "codes" in conf:
        return list(conf["codes"])
    cell_re = conf.get("cell", BOX_CELL)
    lead_re = conf.get("lead", BOX_LEAD) if "lead" in conf else BOX_LEAD
    out = []
    for row in rows.split("\n"):
        found = []
        for cell in row.split(" | "):
            raw = cell.strip()
            if "cell" in conf:
                m = cell_re.match(raw)
                if m:
                    found.append(m.group(1))
                continue
            if re.fullmatch(r"\(\s*[IVX]+\s*\)", raw):
                continue
            c = re.sub(r"[└─┘{}()*\[\]]", "", raw).strip()
            # A cell of codes only, two at times ("2TS AZ", "209 215"), "=" or a dotted field after.
            toks = re.sub(r"[=…\.]+$", "", c).split()
            if re.fullmatch(r"\d{1,3}( 000)+", c):
                continue  # an amount printed on the form (40 000 000), not codes
            token = conf.get("token")
            if toks and len(toks) <= 3 and all(re.fullmatch(r"[0-9A-Z][0-9A-Z\-]{1,5}", t) for t in toks) and \
                    any(BOX_CELL.match(t) or (token and token.match(t)) for t in toks):
                # Another form's box printed beside (2561: "2TS AZ", 2TS of the 2042) is left out.
                found += [t for t in toks if BOX_CELL.match(t) or (token and token.match(t))]
            elif lead_re is not None and (m := lead_re.match(c)):
                found.append(m.group(1))
        found = [c for c in found if c not in STOP and not re.fullmatch(r"(19|20)\d\d", c)]
        if any(not secondary.match(c) for c in found):
            found = [c for c in found if not secondary.match(c)]
        out += [c for c in found if c not in out]
    return out


def _code_of(text):
    """The Catala code of a part: its catala and catala-metadata blocks before the tests."""
    text = text.split("\n### Tests", 1)[0]
    return "\n".join(re.findall(r"```catala(?:-metadata)?\n(.*?)```", text, flags=re.S))


def covered_boxes(code, boxes):
    """The boxes of `boxes` the code names (identifiers, comments, ranges in comments)."""
    found = set()
    idents = {t.lower() for t in re.findall(r"[A-Za-zÀ-ÿœ0-9_]+", re.sub(r"#.*", "", code))}
    comments = "\n".join(re.findall(r"#(.*)", code))
    # Boxes named by their printed label (forms without codes, BOXES "codes"): the label
    # in a comment, whatever the case, the longest labels first so that a label inside
    # a longer one is not counted for it.
    labels = [b for b in boxes if re.search(r"[a-zà-ÿ ]", b)]
    if labels:
        flat = " ".join(c.strip() for c in comments.split("\n")).replace("’", "'").lower()
        for b in sorted(labels, key=len, reverse=True):
            pat = re.compile(rf"(?<![\w–-]){re.escape(b.replace('’', chr(39)).lower())}(?![\w])")
            if pat.search(flat):
                found.add(b)
                flat = pat.sub(lambda m: " " * len(m.group(0)), flat)
        boxes = [b for b in boxes if b not in labels]
    norm = {b: b.lower().replace("-", "_") for b in boxes}
    for b, n in norm.items():
        pat = re.compile(rf"(^|_){BOX_WORDS}_{re.escape(n)}(_|$)")
        if n in idents or any(pat.search(i) for i in idents) or \
                any(i in (f"ligne{n}", f"case{n}", f"code{n}") for i in idents):
            found.add(b)
            continue
        guard = r"(?<!art\. )(?<!article )(?<!n° )" if b.isdigit() else ""
        if re.search(rf"{guard}(?<![\w,.\-]){re.escape(b)}(?![\w\-]|,\d|\s?%|\s?€)", comments):
            found.add(b)
    order = {b: i for i, b in enumerate(boxes)}
    alt = "|".join(re.escape(b) for b in sorted(boxes, key=len, reverse=True))
    if alt:
        for a, z in re.findall(rf"(?<![\w\-])({alt}) à ({alt})(?![\w\-])", comments):
            if order[a] < order[z]:
                found |= set(boxes[order[a]:order[z] + 1])
    return found


def _types_code(path, text):
    """The Catala code of the _types modules a part uses: a part held in several
    millésimes takes its enumerations and structures, so some box names, from
    formulaires/<service>/<form>/article_<part>_types.catala_fr."""
    out = []
    form_dir = os.path.dirname(os.path.dirname(path))
    for name in re.findall(r"^> Usage de (\S+_types)$", text, flags=re.M):
        for f in sorted(os.listdir(form_dir)):
            if not f.endswith("_types.catala_fr"):
                continue
            t = open(os.path.join(form_dir, f), encoding="utf-8").read()
            if re.search(rf"^> Module {re.escape(name)}$", t, flags=re.M):
                out.append(_code_of(t))
    return "\n" + "\n".join(out) if out else ""


def coverage():
    """[(src, part, boxes, covered, in_catala)] for every part of every form."""
    out = []
    for src in SOURCES:
        for part in src["parts"]:
            base = os.path.join(FORMS, src["dir"], f"article_{part['num']}")
            path = base + ".catala_fr" if os.path.exists(base + ".catala_fr") else base + ".md"
            if not os.path.exists(path):
                continue
            text = open(path, encoding="utf-8").read()
            m = re.search(r"\n### Formulaire\n(.*?)(?=\n### |\Z)", text, flags=re.S)
            conf, secondary = _box_conf(src["dir"], part["num"])
            boxes = form_boxes(m.group(1), conf, secondary) if m else []
            in_catala = path.endswith(".catala_fr")
            covered = covered_boxes(_code_of(text) + _types_code(path, text), boxes) if in_catala else set()
            out.append((src, part, boxes, covered, in_catala))
    return out


COVERAGE_MD = os.path.join(ROOT, "formulaires", "COVERAGE.md")


def coverage_text():
    rows = coverage()
    per_form = {}
    for src, _part, boxes, covered, in_catala in rows:
        k = (src["name"], src["year"], src["dir"])
        t = per_form.setdefault(k, [0, 0, 0, 0])
        t[0] += 1
        t[1] += 1 if in_catala else 0
        t[2] += len(boxes)
        t[3] += len(covered)
    tb = sum(t[2] for t in per_form.values())
    tc = sum(t[3] for t in per_form.values())
    out = ["# Formulaires: boxes in Catala", "",
           "For every form, millésime and part, the boxes printed on the form and whether the",
           "Catala of the part computes or describes them. Written by",
           "`python3 -I law-tools/sync/formulaires.py coverage`; `formulaires.py check` fails when it is",
           "stale. The rule (what counts as a box, when it is covered) is in",
           "[README.md](README.md#coverage).", "",
           f"Total: {tc} of {tb} boxes ({100 * tc // tb if tb else 0} %).", "",
           "| Form | Millésime | Parts in Catala | Boxes | In Catala | % |",
           "|---|---|---|---|---|---|"]
    for (name, year, d), (np_, nc, b, c) in sorted(per_form.items(), key=lambda kv: (kv[0][0], -kv[0][1])):
        out.append(f"| [{name}]({d}/README.md) | {year} | {nc} of {np_} | {b} | {c} | "
                   f"{100 * c // b if b else '–'} |")
    out += ["", "## By part", ""]
    last = None
    for src, part, boxes, covered, in_catala in rows:
        if (src["dir"]) != last:
            out += [f"### {src['name']} {src['year']}", ""]
            last = src["dir"]
        state = "in Catala" if in_catala else "text only"
        rel = f"{src['dir']}/article_{part['num']}.{'catala_fr' if in_catala else 'md'}"
        out.append(f"- [{part['label']}]({rel}) ({state}): {len(covered)} of {len(boxes)} boxes")
        if boxes:
            yes = [b for b in boxes if b in covered]
            no = [b for b in boxes if b not in covered]
            if yes:
                out.append(f"  - in Catala: {', '.join(yes)}")
            if no:
                out.append(f"  - not: {', '.join(no)}")
    return "\n".join(out) + "\n"


def cmd_coverage(args):
    text = coverage_text()
    if args.boxes:
        for src, part, boxes, covered, _ in coverage():
            if args.boxes in src["dir"]:
                print(src["dir"], part["num"], " ".join(b + ("" if b in covered else "-") for b in boxes))
        return
    with open(COVERAGE_MD, "w", encoding="utf-8") as h:
        h.write(text)
    print(text.split("\n## By part")[0])


def existing():
    """The .md files sync owns: every one under formulaires/ but COVERAGE.md (coverage writes it)."""
    return [p for p in files_under(FORMS, ".md") if p != COVERAGE_MD]


def cmd_sync(args):
    want, _ = plan()
    n = write_changed(want)
    gone = [p for p in existing() if p not in want]
    for p in gone:
        os.remove(p)
    print(f"{n} files written, {len(gone)} removed")


def cmd_check(args):
    want, quotes = plan()
    bad = out_of_sync(want, existing())
    for p in bad[:20]:
        print("error:", rel(p), "is not what sync writes")
    for p, body in sorted(quotes.items()):
        for para in normes.unquoted(p, body):
            bad.append(p)
            print("error:", rel(p), "does not quote:", para[:80])
    for e in placeholder_errors(files_under(FORMS, ".catala_fr")):
        bad.append(e)
        print("error:", e)
    if not os.path.exists(COVERAGE_MD) or open(COVERAGE_MD, encoding="utf-8").read() != coverage_text():
        bad.append(COVERAGE_MD)
        print("error: formulaires/COVERAGE.md is stale: run formulaires.py coverage")
    print(f"formulaires: {len(want)} files compared with the PDF lines; {len(quotes)} parts in Catala quote their text")
    if bad:
        sys.exit(1)


def cmd_implement(args):
    """Turns a part of a form into a part in Catala: its text, a module
    heading, empty declarations and a Tests section to fill in."""
    md = os.path.abspath(args.part)
    if not (md.startswith(FORMS + os.sep) and os.path.basename(md).startswith("article_") and md.endswith(".md")):
        sys.exit("give the article_<part>.md of a form under formulaires/")
    out = md[:-3] + ".catala_fr"
    if os.path.exists(out):
        sys.exit(f"{os.path.relpath(out, ROOT)} exists")
    rel = os.path.relpath(os.path.dirname(md), FORMS)
    src = next((s for s in SOURCES if s["dir"] == rel), None)
    if src is None:
        sys.exit(f"{rel} is no form of SOURCES")
    num = os.path.basename(md)[len("article_"):-3]
    text = open(md).read().rstrip()
    head, _, rest = text.partition("\n### ")
    body = f"""> Module {src['module']}_{num}

{head.rstrip()}

{PLACEHOLDER} (Dire aussi ce que
le formulaire laisse au déclarant.)

```catala-metadata
déclaration champ d'application À_écrire:
  résultat fait contenu booléen
```

```catala
champ d'application À_écrire:
  définition fait égal à faux
```

### {rest.rstrip()}

### Tests
"""
    open(out, "w").write(body)
    os.remove(md)
    print(os.path.relpath(out, ROOT))
    print("Next: declare the scopes, write the code and the #[test] scopes; then formulaires.py sync and law.py sync (modules/ links).")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync").set_defaults(fn=cmd_sync)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    c = sub.add_parser("coverage")
    c.add_argument("--boxes", help="print the boxes of the forms whose folder holds this text (covered, or with -)")
    c.set_defaults(fn=cmd_coverage)
    i = sub.add_parser("implement")
    i.add_argument("part")
    i.set_defaults(fn=cmd_implement)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
