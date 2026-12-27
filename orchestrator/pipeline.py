"""Pipeline : enchaîne les modules du projet.

Les modules sont INJECTÉS dans le pipeline : il ne sait pas s'il utilise
le vrai module ou un mock. C'est build_pipeline() qui fait le choix.
"""
import os
from collections.abc import Callable
from dataclasses import dataclass

from dotenv import load_dotenv

from contracts.answer import AskResult
from contracts.compile import CompileResult
from contracts.db import DbConfig
from contracts.kpi import KpiResult
from contracts.schema import SchemaMetadata
from contracts.semantic import SemanticModel
from orchestrator import mocks


@dataclass
class Pipeline:
    explore: Callable[[DbConfig], SchemaMetadata]
    enrich: Callable[[SchemaMetadata], SemanticModel]
    nl_to_script: Callable[[str, SemanticModel], str]
    compile_script: Callable[[str, SemanticModel], CompileResult]
    execute: Callable[[str, DbConfig], KpiResult]

    def prepare(self, config: DbConfig) -> SemanticModel:
        """Étapes 1-2 : une seule fois par base de données."""
        mld = self.explore(config)
        return self.enrich(mld)

    def ask(self, question: str, sem: SemanticModel, config: DbConfig) -> AskResult:
        """Étapes 4-5-6 : à chaque question."""
        script = self.nl_to_script(question, sem)
        compilation = self.compile_script(script, sem)
        if not compilation.success:
            return AskResult(question=question, script=script, compilation=compilation)
        kpi = self.execute(compilation.sql, config)
        return AskResult(question=question, script=script,
                         compilation=compilation, kpi=kpi)


def mocked_modules() -> set[str]:
    """Lit MOCK_MODULES dans le .env, ex. : semantic,nl2script,compiler,executor"""
    load_dotenv()
    raw = os.getenv("MOCK_MODULES", "semantic,nl2script,compiler,executor")
    return {name.strip() for name in raw.split(",") if name.strip()}


def build_pipeline(mocked: set[str] | None = None) -> Pipeline:
    """Construit le pipeline en choisissant, module par module, vrai ou mock."""
    if mocked is None:
        mocked = mocked_modules()

    if "explorer" in mocked:
        explore = mocks.mock_explore
    else:
        from modules.explorer import explore

    if "semantic" in mocked:
        enrich = mocks.mock_enrich
    else:
        from modules.semantic import enrich

    if "nl2script" in mocked:
        nl_to_script = mocks.mock_nl_to_script
    else:
        from modules.nl2script import nl_to_script

    if "compiler" in mocked:
        compile_script = mocks.mock_compile_script
    else:
        from modules.compiler import compile_script

    if "executor" in mocked:
        execute = mocks.mock_execute
    else:
        from modules.executor import execute

    return Pipeline(explore, enrich, nl_to_script, compile_script, execute)