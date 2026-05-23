"""
A/B Testing Engine
==================
Compares two prompt versions head-to-head on the same input.
Produces side-by-side metrics and statistical winner selection.

Educational Note:
-----------------
A/B testing for prompts works like A/B testing for web pages:
you keep everything constant except the variable you're testing
(the prompt), run both, and measure which performs better.
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

from backend.services.execution_engine import PromptExecutionEngine, ExecutionResult
from backend.services.evaluation_engine import EvaluationEngine, EvaluationResult

logger = logging.getLogger(__name__)


@dataclass
class ABTestResult:
    """Complete A/B test comparison report."""
    # Execution results
    result_a: ExecutionResult = None
    result_b: ExecutionResult = None
    # Evaluation results
    eval_a: EvaluationResult = None
    eval_b: EvaluationResult = None
    # Comparison metrics
    latency_diff_ms: float = 0.0
    token_diff: int = 0
    cost_diff: float = 0.0
    similarity_between: float = 0.0
    winner: str = "TIE"           # "A", "B", or "TIE"
    winner_reason: str = ""
    summary: dict = field(default_factory=dict)


class ABTestingEngine:
    """
    Engine for running side-by-side prompt comparisons.
    
    Usage:
        engine = ABTestingEngine(api_key="sk-...")
        result = engine.run_test(
            template_a="Summarize: {text}",
            template_b="Give key points from: {text}",
            variables={"text": "..."},
            model="gpt-4o-mini",
        )
    """

    def __init__(self, api_key: str = ""):
        self.executor = PromptExecutionEngine(api_key=api_key)
        self.evaluator = EvaluationEngine()

    def run_test(
        self,
        template_a: str,
        template_b: str,
        variables: dict = None,
        system_prompt_a: str = "",
        system_prompt_b: str = "",
        model_a: str = "gpt-4o-mini",
        model_b: str = "gpt-4o-mini",
        temperature_a: float = 0.7,
        temperature_b: float = 0.7,
        ground_truth: str = "",
        input_text: str = "",
    ) -> ABTestResult:
        """Run both prompts and compare results."""
        variables = variables or {}

        # ── Execute both prompts ──
        result_a = self.executor.execute(
            template=template_a, variables=variables,
            system_prompt=system_prompt_a, model=model_a,
            temperature=temperature_a,
        )
        result_b = self.executor.execute(
            template=template_b, variables=variables,
            system_prompt=system_prompt_b, model=model_b,
            temperature=temperature_b,
        )

        # ── Determine effective input text ──
        effective_input = input_text or template_a.format(**variables) if variables else template_a

        # ── Evaluate both outputs ──
        eval_a = self.evaluator.evaluate(
            input_text=effective_input,
            output_text=result_a.output,
            ground_truth=ground_truth,
        )
        eval_b = self.evaluator.evaluate(
            input_text=effective_input,
            output_text=result_b.output,
            ground_truth=ground_truth,
        )

        # ── Cross-similarity between A and B outputs ──
        similarity = self.evaluator.compute_similarity(result_a.output, result_b.output)

        # ── Determine winner ──
        winner, reason = self._determine_winner(result_a, result_b, eval_a, eval_b)

        # ── Build summary ──
        summary = {
            "prompt_a": {"latency": result_a.latency_ms, "tokens": result_a.total_tokens,
                         "cost": result_a.estimated_cost, "overall": eval_a.overall_score},
            "prompt_b": {"latency": result_b.latency_ms, "tokens": result_b.total_tokens,
                         "cost": result_b.estimated_cost, "overall": eval_b.overall_score},
        }

        return ABTestResult(
            result_a=result_a,
            result_b=result_b,
            eval_a=eval_a,
            eval_b=eval_b,
            latency_diff_ms=round(result_a.latency_ms - result_b.latency_ms, 2),
            token_diff=result_a.total_tokens - result_b.total_tokens,
            cost_diff=round(result_a.estimated_cost - result_b.estimated_cost, 6),
            similarity_between=similarity,
            winner=winner,
            winner_reason=reason,
            summary=summary,
        )

    @staticmethod
    def _determine_winner(
        res_a: ExecutionResult, res_b: ExecutionResult,
        eval_a: EvaluationResult, eval_b: EvaluationResult,
    ) -> tuple[str, str]:
        """
        Multi-factor winner selection.
        Weights: overall_score (50%), cost (20%), latency (15%), hallucination (15%).
        """
        score_a = 0.0
        score_b = 0.0

        # Overall quality (50%)
        if eval_a.overall_score > eval_b.overall_score:
            score_a += 50
        elif eval_b.overall_score > eval_a.overall_score:
            score_b += 50
        else:
            score_a += 25
            score_b += 25

        # Cost efficiency (20%)
        if res_a.estimated_cost < res_b.estimated_cost:
            score_a += 20
        elif res_b.estimated_cost < res_a.estimated_cost:
            score_b += 20
        else:
            score_a += 10
            score_b += 10

        # Latency (15%)
        if res_a.latency_ms < res_b.latency_ms:
            score_a += 15
        elif res_b.latency_ms < res_a.latency_ms:
            score_b += 15
        else:
            score_a += 7.5
            score_b += 7.5

        # Hallucination (15%) — lower is better
        if eval_a.hallucination_score < eval_b.hallucination_score:
            score_a += 15
        elif eval_b.hallucination_score < eval_a.hallucination_score:
            score_b += 15
        else:
            score_a += 7.5
            score_b += 7.5

        diff = abs(score_a - score_b)
        if diff < 5:
            return "TIE", f"Scores too close (A: {score_a:.0f}, B: {score_b:.0f})"
        elif score_a > score_b:
            return "A", f"Prompt A wins with composite score {score_a:.0f} vs {score_b:.0f}"
        else:
            return "B", f"Prompt B wins with composite score {score_b:.0f} vs {score_a:.0f}"
