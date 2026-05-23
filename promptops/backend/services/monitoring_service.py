"""
Monitoring Service
==================
Persists and queries token usage, latency metrics, and cost data.
Powers the monitoring dashboard with time-series analytics.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy import func

from db.models import TokenUsage, LatencyMetric, Evaluation, generate_id

logger = logging.getLogger(__name__)


class MonitoringService:
    """Record and query operational metrics for prompts."""

    def __init__(self, session):
        self.session = session

    # ── Record ─────────────────────────────────────────────────────────────

    def record_token_usage(
        self, prompt_id: str, version_id: str, model: str,
        input_tokens: int, output_tokens: int, cost: float,
        user_id: str = "demo-user-01",
    ):
        usage = TokenUsage(
            id=generate_id(), prompt_id=prompt_id, version_id=version_id,
            user_id=user_id, model=model,
            input_tokens=input_tokens, output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens, estimated_cost=cost,
        )
        self.session.add(usage)
        self.session.commit()

    def record_latency(
        self, prompt_id: str, version_id: str, model: str,
        response_time_ms: float, model_latency_ms: float = None,
    ):
        metric = LatencyMetric(
            id=generate_id(), prompt_id=prompt_id, version_id=version_id,
            model=model, response_time_ms=response_time_ms,
            model_latency_ms=model_latency_ms or response_time_ms,
            total_latency_ms=response_time_ms,
        )
        self.session.add(metric)
        self.session.commit()

    def record_evaluation(
        self, prompt_id: str, version_id: str, input_text: str,
        output_text: str, model: str, latency_ms: float,
        input_tokens: int, output_tokens: int, cost: float,
        eval_result=None, ground_truth: str = "",
    ):
        evaluation = Evaluation(
            id=generate_id(), prompt_id=prompt_id, version_id=version_id,
            input_text=input_text, output_text=output_text,
            ground_truth=ground_truth, model_used=model,
            latency_ms=latency_ms, input_tokens=input_tokens,
            output_tokens=output_tokens, total_tokens=input_tokens + output_tokens,
            estimated_cost=cost,
        )
        if eval_result:
            evaluation.relevance_score = eval_result.relevance_score
            evaluation.faithfulness_score = eval_result.faithfulness_score
            evaluation.hallucination_score = eval_result.hallucination_score
            evaluation.toxicity_score = eval_result.toxicity_score
            evaluation.similarity_score = eval_result.similarity_score

        self.session.add(evaluation)
        self.session.commit()
        return evaluation

    # ── Queries ────────────────────────────────────────────────────────────

    def get_total_tokens(self, days: int = 30) -> dict:
        since = datetime.utcnow() - timedelta(days=days)
        rows = (self.session.query(
            func.sum(TokenUsage.input_tokens),
            func.sum(TokenUsage.output_tokens),
            func.sum(TokenUsage.total_tokens),
            func.sum(TokenUsage.estimated_cost),
        ).filter(TokenUsage.created_at >= since).first())

        return {
            "input_tokens": rows[0] or 0,
            "output_tokens": rows[1] or 0,
            "total_tokens": rows[2] or 0,
            "total_cost": round(rows[3] or 0, 4),
        }

    def get_token_trend(self, days: int = 30):
        since = datetime.utcnow() - timedelta(days=days)
        return (self.session.query(TokenUsage)
                .filter(TokenUsage.created_at >= since)
                .order_by(TokenUsage.created_at)
                .all())

    def get_latency_stats(self, prompt_id: str = None) -> dict:
        q = self.session.query(LatencyMetric.total_latency_ms)
        if prompt_id:
            q = q.filter(LatencyMetric.prompt_id == prompt_id)
        values = [r[0] for r in q.all()]
        if not values:
            return {"avg": 0, "p50": 0, "p95": 0, "p99": 0, "count": 0}

        values.sort()
        n = len(values)
        return {
            "avg": round(sum(values) / n, 2),
            "p50": round(values[int(n * 0.5)], 2),
            "p95": round(values[int(n * 0.95)], 2) if n > 1 else values[0],
            "p99": round(values[int(n * 0.99)], 2) if n > 1 else values[0],
            "count": n,
        }

    def get_evaluations(self, prompt_id: str = None, limit: int = 100):
        q = self.session.query(Evaluation)
        if prompt_id:
            q = q.filter(Evaluation.prompt_id == prompt_id)
        return q.order_by(Evaluation.created_at.desc()).limit(limit).all()

    def get_model_usage_breakdown(self):
        return (self.session.query(
            TokenUsage.model,
            func.count(TokenUsage.id),
            func.sum(TokenUsage.total_tokens),
            func.sum(TokenUsage.estimated_cost),
        ).group_by(TokenUsage.model).all())
