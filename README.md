# KPI Compiler — Projet de Compilation (ENSIAS 2026–2027)

Système qui génère des **indicateurs clés de performance (KPI)** à partir d'une base de données existante, à partir d'une question en **langage naturel**.

> « Quelle est la masse salariale par département ? » → 📊

L'utilisateur n'a besoin de connaître ni SQL ni la structure de la base.

---

## 1. Fonctionnement

```
Question en français
      │  nl2script (LLM local)
      ▼
Script DSL            AFFICHER TOTAL(EMP[SAL]) APPELÉ masse_salariale REGROUPE_PAR DEPT[DNAME]
      │  compiler (lexical → syntaxique → sémantique → génération)
      ▼
Requête SQL           SELECT d.DNAME, SUM(e.SAL) ... JOIN ... GROUP BY ...
      │  executor (lecture seule)
      ▼
Résultats → KPI → Interface (tableau + graphique)
```

En amont, une seule fois par base :
- **explorer** lit le dictionnaire de données et reconstruit le MLD ;
- **semantic** utilise le LLM pour comprendre le sens métier des tables et colonnes (avec validation humaine si la confiance est faible).

SGBD supportés : **Oracle**, **PostgreSQL**, **MySQL**.

---

## 2. Structure du dépôt

```
contracts/        Formats des données échangées entre modules (Pydantic)
modules/
  explorer/       Étape 1 — Exploration de la base, reconstruction du MLD
  semantic/       Étape 2 — Compréhension sémantique (LLM) + confiance
  nl2script/      Étape 4 — Question en langage naturel → script DSL (LLM)
  compiler/       Étape 5 — Compilateur DSL → SQL
  executor/       Étape 6 — Exécution des requêtes et calcul des KPI
orchestrator/     Enchaînement des modules (pipeline) + API FastAPI
ui/               Interface graphique
tests/e2e/        Tests de bout en bout (questions KPI de référence)
docs/             Architecture, grammaire du DSL
```

---

## 3. Ce que chaque module doit fournir

Chaque module expose une seule fonction publique dans son `__init__.py`, avec exactement cette signature :

| Module | Fonction à exposer |
|---|---|
| `explorer` | `explore(config: DbConfig) -> SchemaMetadata` |
| `semantic` | `enrich(meta: SchemaMetadata) -> SemanticModel` |
| `nl2script` | `nl_to_script(question: str, sem: SemanticModel) -> str` |
| `compiler` | `compile_script(script: str, sem: SemanticModel) -> CompileResult` |
| `executor` | `execute(sql: str, config: DbConfig) -> KpiResult` |

Les types (`DbConfig`, `SchemaMetadata`, …) sont définis dans `contracts/`. **Respectez-les et l'assemblage fonctionnera automatiquement.**

Exemple d'import dans votre module :

```python
from contracts.db import DbConfig
from contracts.schema import SchemaMetadata
```

> Votre code existant ne respecte pas encore le contrat ? Poussez-le quand même dans votre dossier : l'intégrateur écrira un adaptateur.

---

## 4. Installation

Prérequis : **Python 3.12**, **Git**, **Ollama** (pour les modules LLM), et un SGBD (Oracle XE, PostgreSQL ou MySQL).

### Avec uv (recommandé)

```bash
pip install uv
git clone https://github.com/YSR-FDL/Projet-compilation-kpi-compiler.git
cd Projet-compilation-kpi-compiler
uv sync
```

### Sans uv

```bash
python -m venv .venv
# Linux/macOS : source .venv/bin/activate
# Windows     : .venv\Scripts\Activate.ps1
pip install -e .
```

### Configuration

```bash
cp .env.example .env      # Windows : copy .env.example .env
```

Puis remplissez `.env` avec vos propres paramètres de connexion.

---

## 5. Lancer le projet

```bash
uv run uvicorn orchestrator.api:app --reload   # API (http://localhost:8000/docs)
uv run pytest                                   # Tests
```