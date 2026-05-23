# PromptOps Platform

**Enterprise-grade Prompt Lifecycle Management System**

A full-stack PromptOps platform for creating, versioning, testing, evaluating, monitoring, and deploying LLM prompts as production artifacts. Built for education and portfolio-grade demonstration of real-world LLMOps workflows.

---

## Features

**Prompt Registry** — Create, tag, and manage prompt templates with full metadata tracking. Each prompt carries its category, owner, model target, deployment stage, and evaluation criteria.

**Prompt Versioning** — Every edit produces a new immutable version. Compare versions side-by-side with diff highlighting, rollback to any previous version, and promote stable versions through deployment stages.

**Prompt Execution** — Run prompts against OpenAI models (GPT-4o, GPT-4o-mini) with dynamic variable substitution, configurable temperature, and real-time token/latency/cost tracking. Falls back to simulation mode when no API key is configured.

**A/B Testing Lab** — Compare two prompt versions head-to-head on identical inputs. The engine evaluates both outputs on relevance, faithfulness, hallucination, toxicity, and consistency, then declares a winner with a weighted scoring breakdown and radar chart visualization.

**Evaluation Engine** — Score every execution across 10 dimensions: relevance, faithfulness, hallucination detection, semantic similarity, toxicity, consistency, latency, token usage, cost, and output stability. Supports ground-truth comparison and reference-free evaluation.

**Hallucination Detection** — Combines embedding-based similarity, keyword overlap, and contradiction heuristics to produce a hallucination score with confidence levels and risk classification (Low / Medium / High / Critical).

**Token & Cost Monitoring** — Track input/output/total tokens and estimated cost per execution, per prompt, per model. Dashboards show cumulative spend, stacked usage over time, and model-level efficiency comparisons.

**Latency Monitoring** — Record end-to-end response times with computed P50/P95/P99 percentiles. Visualize latency distributions, time-series trends, and per-model performance.

**GitHub Integration** — Snapshot every prompt version as a JSON artifact. Browse commit history, view diffs between snapshots, and export deployment manifests. Works with local file storage when no GitHub token is configured.

**Deployment Pipeline** — Promote prompts through Development → Staging → Production stages. Production promotions require a pre-deployment checklist (evaluation score thresholds, A/B test completion, review sign-off). Full rollback support with audit trail.

**Audit Logging** — Every significant action (create, update, promote, rollback, deploy) is recorded with timestamp, actor, entity, and metadata.

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│                 Streamlit Frontend               │
│  Dashboard │ Registry │ Editor │ A/B Lab │ ...   │
├─────────────────────────────────────────────────┤
│              Backend Services Layer              │
│  PromptRegistry  │  ExecutionEngine              │
│  EvaluationEngine│  ABTestingEngine              │
│  MonitoringService│ GitHubIntegrationService     │
├─────────────────────────────────────────────────┤
│           Data Layer (SQLAlchemy ORM)             │
│  SQLite (default) │ PostgreSQL-ready             │
├─────────────────────────────────────────────────┤
│           External Integrations                  │
│  OpenAI API │ GitHub API │ HuggingFace (planned) │
└─────────────────────────────────────────────────┘
```

---

## Quick Start

### Prerequisites

- Python 3.10+
- An OpenAI API key (optional — the platform runs in simulation mode without one)

### Installation

```bash
# Clone the repository
git clone https://github.com/your-org/promptops-platform.git
cd promptops-platform

# Create virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Download NLTK data (used by evaluation engine)
python -c "import nltk; nltk.download('punkt', quiet=True); nltk.download('punkt_tab', quiet=True)"

# Configure environment
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY (optional)

# Launch the platform
streamlit run app.py
```

The application opens at `http://localhost:8501`. Demo data is seeded automatically on first run.

### Docker

```bash
docker-compose up --build
```

---

## Project Structure

```
promptops/
├── app.py                          # Streamlit entry point & page router
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── .env.example
├── .gitignore
│
├── configs/
│   └── settings.py                 # Dataclass-based configuration
│
├── db/
│   ├── __init__.py                 # Session factory & demo data seeder
│   └── models.py                   # SQLAlchemy ORM (11 tables)
│
├── backend/
│   └── services/
│       ├── prompt_registry.py      # CRUD + audit logging
│       ├── execution_engine.py     # LangChain-based LLM execution
│       ├── evaluation_engine.py    # 10-metric scoring engine
│       ├── ab_testing_engine.py    # Head-to-head comparison
│       ├── monitoring_service.py   # Token, cost, latency tracking
│       └── github_service.py       # Snapshot & diff management
│
├── frontend/
│   └── pages/
│       ├── dashboard.py            # KPI overview
│       ├── prompt_registry.py      # Browse & create prompts
│       ├── prompt_editor.py        # Edit, execute, version
│       ├── version_comparison.py   # Side-by-side diff viewer
│       ├── ab_testing.py           # A/B experiment runner
│       ├── evaluation_dashboard.py # Quality analytics
│       ├── monitoring_dashboard.py # Token/cost/latency charts
│       ├── deployment_console.py   # Stage promotion pipeline
│       └── github_history.py       # Commit log & artifact export
│
├── prompts/                        # Example prompt artifacts (JSON)
├── evaluations/                    # Sample evaluation datasets
├── tests/                          # pytest unit & integration tests
└── .github/
    └── workflows/
        └── ci.yml                  # Lint, test, Docker build
```

---

## Configuration

All configuration flows through environment variables (see `.env.example`):

| Variable | Purpose | Required |
|---|---|---|
| `OPENAI_API_KEY` | OpenAI API access | No (simulation mode without it) |
| `HUGGINGFACE_API_KEY` | HuggingFace model access | No |
| `GITHUB_TOKEN` | GitHub API for prompt commits | No |
| `GITHUB_REPO` | Target repo for prompt storage | No |
| `DATABASE_URL` | SQLite or PostgreSQL URI | No (defaults to SQLite) |

---

## Running Tests

```bash
pip install pytest pytest-cov
pytest tests/ -v --cov=backend --cov=db
```

---

## Educational Learning Paths

This platform is designed to teach the following LLMOps concepts through hands-on exploration:

1. **Prompt Engineering** — Create and iterate on prompt templates with variable substitution
2. **Version Control for Prompts** — Treat prompts as versionable, diffable artifacts
3. **Experiment Tracking** — Run A/B tests and record outcomes systematically
4. **LLM Evaluation** — Understand relevance, faithfulness, hallucination, and toxicity metrics
5. **Cost Optimization** — Monitor token usage and cost across models to inform model selection
6. **Latency Budgeting** — Track P50/P95/P99 latency to set performance SLAs
7. **Deployment Governance** — Practice promotion workflows with checklists and rollback
8. **Audit & Compliance** — Review audit logs for every action in the system
9. **CI/CD for Prompts** — See how prompt validation and testing fit into GitHub Actions pipelines

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | Streamlit, Plotly |
| Backend | Python, LangChain |
| LLM Provider | OpenAI (GPT-4o, GPT-4o-mini) |
| Database | SQLAlchemy ORM → SQLite / PostgreSQL |
| NLP Utilities | scikit-learn (TF-IDF, cosine similarity), NLTK |
| Containerization | Docker, Docker Compose |
| CI/CD | GitHub Actions |

---

## Future Enhancements

- HuggingFace model integration for local/open-source LLM execution
- MLflow experiment tracking backend
- OpenTelemetry distributed tracing
- Redis semantic caching layer
- Multi-user RBAC with JWT authentication
- LangSmith integration for production trace analysis
- Prompt drift detection with statistical alerting
- Prompt marketplace for sharing and discovery
- Webhook-based deployment triggers
- PostgreSQL migration scripts via Alembic

---

## License

This project is released for educational and portfolio purposes. See LICENSE for details.
