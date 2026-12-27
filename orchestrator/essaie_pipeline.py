"""Test manuel du pipeline (à ne pas pousser)."""
from contracts.db import DbConfig
from orchestrator.pipeline import build_pipeline, mocked_modules

config = DbConfig.from_env()
print("Modules simulés :", mocked_modules())

pipeline = build_pipeline()
sem = pipeline.prepare(config)                       # une fois par base
print(f"{len(sem.mld.tables)} tables, {len(sem.to_review())} éléments à valider")

for question in ["Masse salariale par département ?", "Combien d'employés ?", "erreur"]:
    result = pipeline.ask(question, sem, config)     # à chaque question
    print(f"\n❓ {result.question}\n   script : {result.script}")
    if result.kpi is None:
        print("   ❌", [e.message for e in result.compilation.errors])
    else:
        print(f"   📊 {result.kpi.title} : {result.kpi.rows}")
