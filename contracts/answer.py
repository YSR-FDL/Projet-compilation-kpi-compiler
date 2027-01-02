from pydantic import BaseModel
from contracts.compile import CompileResult
from contracts.kpi import KpiResult

class QuestionNotUnderstoodError(Exception):
    """La question ne peut pas être traduite : le message est montré à l'utilisateur."""


class AskResult(BaseModel):
    question: str
    script: str
    compilation: CompileResult
    kpi: KpiResult | None = None      # None si la compilation a échoué
