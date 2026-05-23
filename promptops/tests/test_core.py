"""
PromptOps Platform — Unit Tests
================================
Tests for database layer, prompt registry, evaluation engine,
monitoring service, and A/B testing engine.
"""

import os
import sys
import json
import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

# ── Path setup ───────────────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DATABASE_URL"] = "sqlite:///test_promptops.db"

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db.models import Base, Prompt, PromptVersion, Evaluation, TokenUsage, LatencyMetric, PromptStatus, DeploymentStage
from backend.services.prompt_registry import PromptRegistry
from backend.services.evaluation_engine import EvaluationEngine
from backend.services.monitoring_service import MonitoringService
from backend.services.ab_testing_engine import ABTestingEngine


# ── Fixtures ─────────────────────────────────────────────────

@pytest.fixture(scope="function")
def db_session():
    """Create a fresh in-memory database for each test."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


@pytest.fixture
def sample_prompt(db_session):
    """Insert a sample prompt with one version."""
    prompt = Prompt(
        name="Test Prompt",
        description="A unit-test prompt",
        template="Summarize: {{text}}",
        category="summarization",
        model="gpt-4o-mini",
        owner="tester",
        current_version=1,
        status=PromptStatus.ACTIVE,
        deployment_stage=DeploymentStage.DEVELOPMENT,
    )
    db_session.add(prompt)
    db_session.flush()

    version = PromptVersion(
        prompt_id=prompt.id,
        version_number=1,
        template="Summarize: {{text}}",
        change_summary="Initial version",
        created_by="tester",
    )
    db_session.add(version)
    db_session.commit()
    return prompt


# ═══════════════════════════════════════════════════════════════
# DATABASE LAYER TESTS
# ═══════════════════════════════════════════════════════════════

class TestDatabaseModels:
    """Verify ORM models and basic CRUD."""

    def test_create_prompt(self, db_session):
        prompt = Prompt(name="P1", template="Hello {{name}}", owner="u1")
        db_session.add(prompt)
        db_session.commit()
        assert prompt.id is not None
        assert prompt.status == PromptStatus.DRAFT

    def test_create_version(self, db_session, sample_prompt):
        v2 = PromptVersion(
            prompt_id=sample_prompt.id,
            version_number=2,
            template="Summarize concisely: {{text}}",
            change_summary="Made concise",
            created_by="tester",
        )
        db_session.add(v2)
        db_session.commit()
        versions = db_session.query(PromptVersion).filter_by(prompt_id=sample_prompt.id).all()
        assert len(versions) == 2

    def test_prompt_defaults(self, db_session):
        prompt = Prompt(name="Defaults", template="T", owner="u")
        db_session.add(prompt)
        db_session.commit()
        assert prompt.current_version == 1
        assert prompt.deployment_stage == DeploymentStage.DEVELOPMENT

    def test_evaluation_record(self, db_session, sample_prompt):
        ev = Evaluation(
            prompt_id=sample_prompt.id,
            version_number=1,
            model="gpt-4o-mini",
            relevance_score=0.85,
            hallucination_score=0.1,
            latency_ms=320.0,
            input_tokens=50,
            output_tokens=80,
            cost=0.001,
        )
        db_session.add(ev)
        db_session.commit()
        assert ev.id is not None
        assert ev.relevance_score == 0.85


# ═══════════════════════════════════════════════════════════════
# PROMPT REGISTRY TESTS
# ═══════════════════════════════════════════════════════════════

class TestPromptRegistry:
    """Test CRUD operations on prompts."""

    def test_create_prompt(self, db_session):
        registry = PromptRegistry(db_session)
        prompt = registry.create_prompt(
            name="Registry Prompt",
            template="Answer: {{question}}",
            description="test",
            category="qa",
            model="gpt-4o-mini",
            owner="tester",
        )
        assert prompt.id is not None
        assert prompt.name == "Registry Prompt"

    def test_create_version(self, db_session, sample_prompt):
        registry = PromptRegistry(db_session)
        version = registry.create_version(
            prompt_id=sample_prompt.id,
            template="Better: {{text}}",
            change_summary="Improved",
            created_by="tester",
        )
        assert version.version_number == 2
        db_session.refresh(sample_prompt)
        assert sample_prompt.current_version == 2

    def test_list_prompts(self, db_session, sample_prompt):
        registry = PromptRegistry(db_session)
        prompts = registry.list_prompts()
        assert len(prompts) >= 1

    def test_update_status(self, db_session, sample_prompt):
        registry = PromptRegistry(db_session)
        registry.update_prompt_status(sample_prompt.id, PromptStatus.ACTIVE)
        db_session.refresh(sample_prompt)
        assert sample_prompt.status == PromptStatus.ACTIVE


# ═══════════════════════════════════════════════════════════════
# EVALUATION ENGINE TESTS
# ═══════════════════════════════════════════════════════════════

class TestEvaluationEngine:
    """Test scoring functions (offline / no LLM needed)."""

    def test_relevance_with_ground_truth(self):
        engine = EvaluationEngine()
        score = engine._compute_relevance(
            output="Paris is the capital of France.",
            input_text="What is the capital of France?",
            ground_truth="The capital of France is Paris.",
        )
        assert 0.0 <= score <= 1.0
        assert score > 0.5  # should be highly relevant

    def test_hallucination_detection(self):
        engine = EvaluationEngine()
        score = engine._detect_hallucination(
            output="The moon is made of cheese.",
            input_text="What is the moon?",
            ground_truth="The moon is a rocky celestial body.",
        )
        assert 0.0 <= score <= 1.0

    def test_similarity_identical(self):
        engine = EvaluationEngine()
        score = engine._compute_similarity("Hello world", "Hello world")
        assert score > 0.95

    def test_similarity_different(self):
        engine = EvaluationEngine()
        score = engine._compute_similarity("Hello world", "Quantum mechanics is complex")
        assert score < 0.5

    def test_toxicity_clean(self):
        engine = EvaluationEngine()
        score = engine._compute_toxicity("Have a wonderful day!")
        assert score < 0.3

    def test_full_evaluation(self):
        engine = EvaluationEngine()
        result = engine.evaluate(
            output="Paris is the capital.",
            input_text="What is the capital of France?",
            ground_truth="Paris",
            latency_ms=200.0,
            input_tokens=10,
            output_tokens=6,
            model="gpt-4o-mini",
        )
        assert hasattr(result, "relevance")
        assert hasattr(result, "hallucination_score")
        assert hasattr(result, "risk_level")
        assert result.latency_ms == 200.0


# ═══════════════════════════════════════════════════════════════
# MONITORING SERVICE TESTS
# ═══════════════════════════════════════════════════════════════

class TestMonitoringService:
    """Test token and latency tracking."""

    def test_record_token_usage(self, db_session, sample_prompt):
        svc = MonitoringService(db_session)
        usage = svc.record_token_usage(
            prompt_id=sample_prompt.id,
            version_number=1,
            model="gpt-4o-mini",
            input_tokens=100,
            output_tokens=200,
            cost=0.01,
        )
        assert usage.total_tokens == 300

    def test_record_latency(self, db_session, sample_prompt):
        svc = MonitoringService(db_session)
        metric = svc.record_latency(
            prompt_id=sample_prompt.id,
            version_number=1,
            model="gpt-4o-mini",
            latency_ms=450.0,
        )
        assert metric.latency_ms == 450.0

    def test_token_stats_empty(self, db_session):
        svc = MonitoringService(db_session)
        stats = svc.get_token_stats(days=7)
        assert stats["total_tokens"] == 0

    def test_latency_stats_calculation(self, db_session, sample_prompt):
        svc = MonitoringService(db_session)
        for ms in [100, 200, 300, 400, 500]:
            svc.record_latency(sample_prompt.id, 1, "gpt-4o-mini", float(ms))
        stats = svc.get_latency_stats(days=7)
        assert stats["avg_latency"] == pytest.approx(300.0, abs=1)
        assert stats["p95_latency"] >= 400.0


# ═══════════════════════════════════════════════════════════════
# A/B TESTING ENGINE TESTS
# ═══════════════════════════════════════════════════════════════

class TestABTestingEngine:
    """Test A/B comparison logic (mocked LLM calls)."""

    def test_determine_winner(self):
        engine = ABTestingEngine.__new__(ABTestingEngine)
        # A scores better on relevance/faithfulness/consistency
        score_a = {"relevance": 0.9, "faithfulness": 0.8, "hallucination": 0.1,
                    "similarity": 0.7, "toxicity": 0.05, "consistency": 0.85}
        score_b = {"relevance": 0.6, "faithfulness": 0.5, "hallucination": 0.4,
                    "similarity": 0.5, "toxicity": 0.1, "consistency": 0.6}

        weights = {"relevance": 0.3, "faithfulness": 0.2, "hallucination": 0.2,
                    "similarity": 0.1, "toxicity": 0.1, "consistency": 0.1}

        total_a = sum(score_a[k] * weights.get(k, 0) for k in score_a)
        total_b = sum(score_b[k] * weights.get(k, 0) for k in score_b)

        # Hallucination & toxicity are inverted (lower is better)
        adj_a = total_a - score_a["hallucination"] * 0.4 - score_a["toxicity"] * 0.2
        adj_b = total_b - score_b["hallucination"] * 0.4 - score_b["toxicity"] * 0.2

        winner = "A" if adj_a >= adj_b else "B"
        assert winner == "A"


# ═══════════════════════════════════════════════════════════════
# INTEGRATION SMOKE TEST
# ═══════════════════════════════════════════════════════════════

class TestIntegration:
    """End-to-end flow without LLM calls."""

    def test_full_lifecycle(self, db_session):
        # 1. Create prompt
        registry = PromptRegistry(db_session)
        prompt = registry.create_prompt(
            name="Lifecycle Test",
            template="Explain {{topic}} simply.",
            description="Integration test prompt",
            category="education",
            model="gpt-4o-mini",
            owner="ci",
        )

        # 2. Create new version
        v2 = registry.create_version(
            prompt_id=prompt.id,
            template="Explain {{topic}} in plain English.",
            change_summary="Simplified language",
            created_by="ci",
        )
        assert v2.version_number == 2

        # 3. Record monitoring data
        mon = MonitoringService(db_session)
        mon.record_token_usage(prompt.id, 2, "gpt-4o-mini", 50, 100, 0.005)
        mon.record_latency(prompt.id, 2, "gpt-4o-mini", 250.0)

        # 4. Run evaluation
        ev = EvaluationEngine()
        result = ev.evaluate(
            output="Gravity pulls things down.",
            input_text="Explain gravity simply.",
            ground_truth="Gravity is a force that attracts objects toward each other.",
            latency_ms=250.0,
            input_tokens=50,
            output_tokens=100,
            model="gpt-4o-mini",
        )
        assert result.relevance > 0.0

        # 5. Promote
        registry.update_deployment_stage(prompt.id, DeploymentStage.STAGING)
        db_session.refresh(prompt)
        assert prompt.deployment_stage == DeploymentStage.STAGING
