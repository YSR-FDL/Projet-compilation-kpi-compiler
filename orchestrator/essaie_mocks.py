"""Test manuel : fait traverser tout le pipeline aux mocks (à ne pas pousser)."""
from contracts.db import DbConfig
from modules.explorer import explore
from orchestrator.mocks import (mock_compile_script, mock_enrich, mock_execute,
                                mock_explore, mock_nl_to_script)

config = DbConfig.from_env()

questions = [
    "Quelle est la masse salariale par département ?",
    "Combien d'employés ?",
    "Une question qui provoque une erreur",
]

for question in questions:
    print(f"\n❓ {question}")
    mld = explore(config)                           # étape 1
    sem = mock_enrich(mld)                          # étape 2
    script = mock_nl_to_script(question, sem)       # étape 4
    print(f"   script : {script}")
    result = mock_compile_script(script, sem)       # étape 5
    if not result.success:
        for err in result.errors:
            print(f"   ❌ {err.phase.value} : {err.message}")
        continue
    print(f"   SQL    : {result.sql}")
    kpi = mock_execute(result.sql, config)          # étape 6
    print(f"   📊 {kpi.title} ({kpi.chart.value}) : {kpi.rows}")

print(f"\nÀ valider par un humain : {len(sem.to_review())} éléments")