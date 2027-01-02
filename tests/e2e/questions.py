"""Les questions KPI de référence, sur la base db/seed_scott_postgres.sql.

`formulaire` est la bonne interprétation : elle sert au test automatique, sans LLM.
scripts/evaluer_llm.py pose les mêmes questions au vrai modèle.
"""


def formulaire(*calculs, regrouper_par=(), filtres=(), tri="AUCUN", limite=0):
    return {
        "calculs": [{"fonction": f, "colonne": c} for f, c in calculs],
        "regrouper_par": list(regrouper_par),
        "filtres": [{"colonne": c, "comparateur": o, "valeur": v} for c, o, v in filtres],
        "tri": tri, "limite": limite,
    }


QUESTIONS = [
    ("Quelle est la masse salariale par département ?",
     formulaire(("TOTAL", "emp.sal"), regrouper_par=["dept.dname"]),
     [["ACCOUNTING", 8750], ["RESEARCH", 10875], ["SALES", 9400]]),
    ("Combien d'employés ?",
     formulaire(("NOMBRE", "emp.empno")), [[14]]),
    ("Quel est le salaire moyen par métier ?",
     formulaire(("MOYENNE", "emp.sal"), regrouper_par=["emp.job"]),
     [["ANALYST", 3000], ["CLERK", 1037.5], ["MANAGER", 2758.33],
      ["PRESIDENT", 5000], ["SALESMAN", 1400]]),
    ("Combien d'employés compte chaque département ?",
     formulaire(("NOMBRE", "emp.empno"), regrouper_par=["dept.dname"]),
     [["ACCOUNTING", 3], ["RESEARCH", 5], ["SALES", 6]]),
    ("Quel est le salaire maximum ?",
     formulaire(("MAXIMUM", "emp.sal")), [[5000]]),
    ("Quel est le total des commissions ?",
     formulaire(("TOTAL", "emp.comm")), [[2200]]),
    ("Combien d'employés gagnent plus de 2500 ?",
     formulaire(("NOMBRE", "emp.empno"), filtres=[("emp.sal", ">", "2500")]), [[5]]),
    ("Combien d'employés ont été embauchés en 1981 ?",
     formulaire(("NOMBRE", "emp.empno"), filtres=[("emp.hiredate", ">=", "1981-01-01"),
                                                  ("emp.hiredate", "<=", "1981-12-31")]),
     [[10]]),
    ("Quels sont les 2 départements avec la plus grande masse salariale ?",
     formulaire(("TOTAL", "emp.sal"), regrouper_par=["dept.dname"],
                tri="DECROISSANT", limite=2),
     [["RESEARCH", 10875], ["SALES", 9400]]),
]

# Jamais utilisées pour régler le prompt : elles mesurent si le système généralise.
# Ne modifiez pas les consignes du LLM pour faire passer l'une d'elles.
QUESTIONS_CONTROLE = [
    ("Combien d'employés par métier ?",
     formulaire(("NOMBRE", "emp.empno"), regrouper_par=["emp.job"]),
     [["ANALYST", 2], ["CLERK", 4], ["MANAGER", 3], ["PRESIDENT", 1], ["SALESMAN", 4]]),
    ("Quel est le salaire minimum par département ?",
     formulaire(("MINIMUM", "emp.sal"), regrouper_par=["dept.dname"]),
     [["ACCOUNTING", 1300], ["RESEARCH", 800], ["SALES", 950]]),
    ("Combien d'employés ont été embauchés après le 1er janvier 1982 ?",
     formulaire(("NOMBRE", "emp.empno"), filtres=[("emp.hiredate", ">", "1982-01-01")]),
     [[3]]),
    ("Quel est le total des salaires et le nombre d'employés ?",
     formulaire(("TOTAL", "emp.sal"), ("NOMBRE", "emp.empno")), [[29025, 14]]),
    ("Quel métier a le salaire moyen le plus élevé ?",
     formulaire(("MOYENNE", "emp.sal"), regrouper_par=["emp.job"],
                tri="DECROISSANT", limite=1), [["PRESIDENT", 5000]]),
    ("Quelle est la masse salariale par ville ?",
     formulaire(("TOTAL", "emp.sal"), regrouper_par=["dept.loc"]),
     [["CHICAGO", 9400], ["DALLAS", 10875], ["NEW YORK", 8750]]),
]


def meme_resultat(obtenu: list[list], attendu: list[list]) -> bool:
    """Compare sans tenir compte de l'ordre des lignes ni des arrondis."""
    def normaliser(lignes):
        return sorted(([round(float(v), 2) if isinstance(v, (int, float)) else v
                        for v in ligne] for ligne in lignes), key=repr)
    return normaliser(obtenu) == normaliser(attendu)
