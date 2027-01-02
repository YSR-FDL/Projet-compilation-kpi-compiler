"""nl2script : formulaire du LLM, mode secours et refus. Aucun Ollama nécessaire."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import modules.nl2script as nl2script
import modules.nl2script.formulaire as formulaire_module
from contracts.answer import QuestionNotUnderstoodError
from contracts.db import DbConfig
from contracts.schema import Column, NormalizedType
from modules import ollama
from modules.compiler import compile_script
from modules.nl2script.formulaire import (build_prompt, build_schema, check_nothing_lost,
                                          check_topic, fill_form, write_script)
from modules.nl2script.regles import nl_to_script as rules
from orchestrator.mocks import mock_enrich, mock_explore
from tests.e2e.questions import formulaire


@pytest.fixture
def sem():
    config = DbConfig(dialect="postgresql", port=5432, database="t", username="u", password="p")
    sem = mock_enrich(mock_explore(config))
    sem.get_table("emp").get_column("sal").synonyms = ["salaire", "masse salariale"]
    sem.get_table("dept").get_column("dname").synonyms = ["département"]
    return sem


# -- Le formulaire -------------------------------------------------------------

def test_grouping_offers_names_rather_than_numbers(sem):
    choices = build_schema(sem)["properties"]["regrouper_par"]["items"]["enum"]
    assert "dept.dname" in choices
    assert "dept.deptno" not in choices and "emp.deptno" not in choices


@pytest.fixture
def sem_with_date(sem):
    sem.mld.get_table("emp").columns.append(Column(
        name="hiredate", original_type="DATE", normalized_type=NormalizedType.DATE))
    return sem


@pytest.mark.parametrize("filters, start, end", [
    ([(">=", "1981-01-01"), ("<=", "1981-12-31")], "1981-01-01", "1981-12-31"),
    ([("==", "1981")], "1981-01-01", "1981-12-31"),
    ([("==", "1980-02")], "1980-02-01", "1980-02-29"),
    ([(">", "1981")], "1982-01-01", "2999-12-31"),
    ([("<", "1981-06-15")], "1900-01-01", "1981-06-14"),
])
def test_date_filters_become_a_period(sem_with_date, filters, start, end):
    script = write_script(formulaire(
        ("NOMBRE", "emp.empno"),
        filtres=[("emp.hiredate", op, value) for op, value in filters]), sem_with_date)
    assert script.endswith(f'PERIODE EMP[HIREDATE] ENTRE "{start}" ET "{end}"')
    assert compile_script(script, sem_with_date).success


def test_unrequested_calculation_is_dropped(sem, monkeypatch):
    answer = formulaire(("TOTAL", "emp.sal"), ("MOYENNE", "emp.sal"))
    monkeypatch.setattr(formulaire_module, "chat_json", lambda *a, **k: dict(answer))
    assert len(fill_form("Masse salariale ?", sem)["calculs"]) == 1
    assert len(fill_form("Masse salariale et salaire moyen ?", sem)["calculs"]) == 2


def test_full_form_compiles(sem):
    script = write_script(formulaire(
        ("TOTAL", "emp.sal"), ("NOMBRE", "emp.empno"), regrouper_par=["dept.dname"],
        filtres=[("emp.sal", ">", "1 000,5"), ("emp.ename", "!=", "KING")], limite=2), sem)
    assert 'SI EMP[SAL] > 1000.5 && EMP[ENAME] != "KING"' in script
    assert script.endswith("DECROISSANT TOP 2")
    assert compile_script(script, sem).success


@pytest.mark.parametrize("question", ["Bonjour", "Combien coûte une pizza ?"])
def test_off_topic_question_is_refused(sem, question):
    with pytest.raises(QuestionNotUnderstoodError):
        check_topic(question, sem)


def test_related_question_is_accepted(sem):
    check_topic("Quelle est la masse salariale ?", sem)
    assert "masse salariale" in build_prompt("x", sem)


@pytest.mark.parametrize("question", ["Combien gagnent plus de 2500 ?", "Salaire par métier"])
def test_forgotten_detail_is_refused(question):
    with pytest.raises(QuestionNotUnderstoodError):
        check_nothing_lost(question, formulaire(("TOTAL", "emp.sal")))


@pytest.mark.parametrize("value", ['x" || EMP[SAL] > "0', "abc\nTOP 1"])
def test_value_cannot_escape_its_quotes(sem, value):
    with pytest.raises(QuestionNotUnderstoodError):
        write_script(formulaire(("TOTAL", "emp.sal"),
                                filtres=[("emp.ename", "==", value)]), sem)


def test_invented_column_falls_back_to_rules(sem, monkeypatch):
    monkeypatch.setattr(nl2script, "fill_form",
                        lambda q, s: formulaire(("TOTAL", "emp.inconnue")))
    script = nl2script.nl_to_script("masse salariale par département", sem)
    assert script.startswith("# Mode secours")
    assert compile_script(script, sem).success


# -- Le mode secours ------------------------------------------------------------

def test_rules_count_the_right_table(sem):
    for question in ("Nombre d'employés par département",
                     "Combien d'employés compte chaque département ?"):
        assert "NOMBRE(EMP[EMPNO])" in rules(question, sem)
        assert rules(question, sem).endswith("REGROUPE_PAR DEPT[DNAME]")


@pytest.mark.parametrize("question", [
    "Bonjour",
    "masse salariale par planète",          # regroupement inconnu : ne pas l'ignorer
    "masse salariale en 1981",              # filtre impossible sans LLM
    "combien de fusées",
])
def test_rules_refuse_rather_than_guess(sem, question):
    with pytest.raises(QuestionNotUnderstoodError):
        rules(question, sem)


# -- Le client Ollama --------------------------------------------------------------

@pytest.fixture
def fake_ollama(monkeypatch):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body):
            self.send_response(code)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            self._send(200, {"models": [{"name": "qwen2.5:3b"}]})

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            if self.path != "/api/chat":
                return self._send(404, {"error": "not found"})
            self._send(200, {"message": {"content": '{"ok": true}'}})

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.mark.parametrize("suffix", ["", "/", "/api/chat"])
def test_any_ollama_url_form_works(fake_ollama, monkeypatch, suffix):
    monkeypatch.setenv("OLLAMA_URL", fake_ollama + suffix)
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:3b")
    assert ollama.chat_json("x", {}) == {"ok": True}
    assert ollama.is_ready()


def test_missing_model_is_not_ready(fake_ollama, monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", fake_ollama)
    monkeypatch.setenv("OLLAMA_MODEL", "absent:1b")
    assert not ollama.is_ready()
