from pydantic import BaseModel
from contracts.compile import CompileResult
from contracts.kpi import KpiResult

class AskResult(BaseModel):
    question: str
    script: str
    compilation: CompileResult
    kpi: KpiResult | None = None      # None si la compilation a échoué