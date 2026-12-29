"""La correction d'un humain doit survivre au redémarrage de l'API."""
import pytest
from fastapi.testclient import TestClient

from orchestrator.api import app


@pytest.fixture(autouse=True)
def environment(tmp_path, monkeypatch):
    """Tout en mock, avec un fichier SQLite jetable pour chaque test."""
    values = {
        "DB_DIALECT": "postgresql", "DB_HOST": "localhost", "DB_PORT": "5432",
        "DB_NAME": "kpi_test", "DB_USER": "test", "DB_USERNAME": "test",
        "DB_PASSWORD": "test",
        "MOCK_MODULES": "explorer,semantic,nl2script,compiler,executor",
        "VALIDATIONS_DB": str(tmp_path / "validations.db"),
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)


CORRECTION = {"target": "emp.sal", "meaning": "Salaire mensuel",
              "role": "measure", "synonyms": ["paie"]}


def get_sal(semantic: dict) -> dict:
    emp = next(t for t in semantic["tables"] if t["table"] == "emp")
    return next(c for c in emp["columns"] if c["column"] == "sal")


def test_correction_survives_restart():
    with TestClient(app) as client:
        assert client.put("/validations", json=CORRECTION).status_code == 200

    with TestClient(app) as client:          # nouveau démarrage : prepare() est relancé
        sal = get_sal(client.get("/semantic").json())

    assert sal["meaning"] == "Salaire mensuel"
    assert sal["synonyms"] == ["paie"]
    assert sal["status"] == "corrected"


def test_unchanged_meaning_is_validated():
    with TestClient(app) as client:
        original = get_sal(client.get("/semantic").json())
        state = client.put("/validations", json={
            "target": "emp.sal", "meaning": original["meaning"],
            "role": original["role"], "synonyms": original["synonyms"],
        }).json()
    assert get_sal(state["semantic"])["status"] == "validated"


def test_reset_restores_llm_analysis():
    with TestClient(app) as client:
        before = client.get("/semantic").json()
        client.put("/validations", json=CORRECTION)
        state = client.delete("/validations/emp.sal").json()
    assert state["semantic"] == before
    assert state["decisions"] == []


def test_decisions_do_not_leak_to_another_database(monkeypatch):
    with TestClient(app) as client:
        client.put("/validations", json=CORRECTION)
    monkeypatch.setenv("DB_NAME", "autre_base")
    with TestClient(app) as client:
        assert client.get("/validations").json()["decisions"] == []


def test_case_is_normalized():
    with TestClient(app) as client:
        state = client.put("/validations",
                           json={**CORRECTION, "target": "EMP.SAL"}).json()
    assert [d["target"] for d in state["decisions"]] == ["emp.sal"]


@pytest.mark.parametrize("change, code", [
    ({"target": "emp.inconnue"}, 404),
    ({"meaning": "   "}, 422),
    ({"role": "nimporte_quoi"}, 422),
])
def test_invalid_decisions_are_refused(change, code):
    with TestClient(app) as client:
        assert client.put("/validations", json={**CORRECTION, **change}).status_code == code
