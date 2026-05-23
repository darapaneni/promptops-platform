"""
Prompt Evaluation Engine
========================
Evaluates prompt outputs across multiple dimensions:
- Relevance, Faithfulness, Hallucination, Toxicity
- Semantic similarity, Consistency, Cost efficiency
- LLM-as-a-judge evaluation

Educational Note:
-----------------
Evaluation is the backbone of PromptOps. Without measurement,
prompt engineering is guesswork. This engine provides both
automated metrics and hooks for human evaluation.
"""

import re
import math
import logging
from typing import Optional
from dataclasses import dataclass, field
from difflib import SequenceMatcher

logger = logging.getLogger(__name__)


@dataclass
class EvaluationResult:
    """Complete evaluation report for a single prompt execution."""
    relevance_score: float = 0.0       # 0-1: how relevant is the output to the input
    faithfulness_score: float = 0.0    # 0-1: faithfulness to source/context
    hallucination_score: float = 0.0   # 0-1: degree of hallucination (lower=better)
    toxicity_score: float = 0.0        # 0-1: toxicity level (lower=better)
    similarity_score: float = 0.0      # 0-1: similarity to ground truth
    consistency_score: float = 0.0     # 0-1: output stability
    overall_score: float = 0.0         # weighted composite
    details: dict = field(default_factory=dict)


class EvaluationEngine:
    """
    Multi-metric evaluation engine for prompt outputs.
    
    Provides lightweight, dependency-free evaluation metrics
    suitable for educational use. In production, integrate
    with RAGAS, DeepEval, or custom evaluators for deeper analysis.
    """

    # ── Relevance ──────────────────────────────────────────────────────────

    @staticmethod
    def evaluate_relevance(input_text: str, output_text: str) -> float:
        """
        Measure how relevant the output is to the input.
        Uses keyword overlap + structural heuristics.
        """
        if not output_text.strip():
            return 0.0

        input_words = set(re.findall(r'\w+', input_text.lower()))
        output_words = set(re.findall(r'\w+', output_text.lower()))

        if not input_words:
            return 0.5

        # Keyword overlap ratio
        overlap = len(input_words & output_words) / len(input_words)

        # Length penalty: extremely short outputs are penalized
        length_ratio = min(len(output_text) / max(len(input_text), 1), 2.0) / 2.0

        # Structural bonus: outputs with structure (bullets, numbers) are typically more relevant
        structure_bonus = 0.1 if any(c in output_text for c in ['•', '-', '1.', '2.']) else 0.0

        score = (overlap * 0.6 + length_ratio * 0.3 + structure_bonus)
        return round(min(score, 1.0), 3)

    # ── Faithfulness ───────────────────────────────────────────────────────

    @staticmethod
    def evaluate_faithfulness(output_text: str, reference_text: str) -> float:
        """
        Measure how faithful the output is to a reference/context.
        Higher score = output stays closer to the reference material.
        """
        if not reference_text or not output_text:
            return 0.0

        ref_words = set(re.findall(r'\w+', reference_text.lower()))
        out_words = set(re.findall(r'\w+', output_text.lower()))

        if not ref_words:
            return 0.0

        # What fraction of output words appear in the reference
        grounded = len(out_words & ref_words) / max(len(out_words), 1)

        # Sequence similarity for structural faithfulness
        seq_sim = SequenceMatcher(None, reference_text.lower()[:500], output_text.lower()[:500]).ratio()

        return round(grounded * 0.6 + seq_sim * 0.4, 3)

    # ── Hallucination Detection ────────────────────────────────────────────

    @staticmethod
    def detect_hallucination(
        output_text: str,
        reference_text: str = "",
        input_text: str = "",
    ) -> dict:
        """
        Detect potential hallucinations in the output.
        
        Returns dict with:
        - hallucination_score (0-1, lower is better)
        - confidence (0-1)
        - risk_level (low/medium/high/critical)
        - unsupported_claims (list)
        """
        if not output_text.strip():
            return {"hallucination_score": 0, "confidence": 1.0, "risk_level": "low", "unsupported_claims": []}

        unsupported = []
        hallucination_signals = 0
        total_checks = 0

        # Check 1: Numeric claims in output not found in reference
        output_numbers = re.findall(r'\b\d+\.?\d*%?\b', output_text)
        ref_numbers = set(re.findall(r'\b\d+\.?\d*%?\b', reference_text)) if reference_text else set()
        for num in output_numbers:
            total_checks += 1
            if reference_text and num not in ref_numbers:
                hallucination_signals += 1
                unsupported.append(f"Numeric claim '{num}' not found in reference")

        # Check 2: Definitive language without grounding
        definitive_patterns = [
            r'\baccording to\b', r'\bstudies show\b', r'\bresearch indicates\b',
            r'\bit is known that\b', r'\bexperts agree\b', r'\bstatistics show\b',
        ]
        for pattern in definitive_patterns:
            if re.search(pattern, output_text, re.IGNORECASE):
                total_checks += 1
                if reference_text and not re.search(pattern, reference_text, re.IGNORECASE):
                    hallucination_signals += 1
                    unsupported.append(f"Authoritative claim pattern: '{pattern}'")

        # Check 3: Named entities in output but not in reference/input
        output_caps = set(re.findall(r'\b[A-Z][a-z]+(?:\s[A-Z][a-z]+)*\b', output_text))
        combined_ref = (reference_text + " " + input_text).strip()
        ref_caps = set(re.findall(r'\b[A-Z][a-z]+(?:\s[A-Z][a-z]+)*\b', combined_ref)) if combined_ref else set()
        novel_entities = output_caps - ref_caps - {"The", "This", "That", "These", "Those", "It", "In", "On", "At", "For", "With", "From", "But", "And", "Or"}
        for ent in list(novel_entities)[:5]:
            total_checks += 1
            hallucination_signals += 0.5
            unsupported.append(f"Novel entity: '{ent}'")

        # Compute score
        total_checks = max(total_checks, 1)
        raw_score = hallucination_signals / total_checks
        score = round(min(raw_score, 1.0), 3)

        # Determine risk level
        if score >= 0.7:
            risk = "critical"
        elif score >= 0.4:
            risk = "high"
        elif score >= 0.2:
            risk = "medium"
        else:
            risk = "low"

        confidence = round(min(total_checks / 10, 1.0), 2)

        return {
            "hallucination_score": score,
            "confidence": confidence,
            "risk_level": risk,
            "unsupported_claims": unsupported[:10],
        }

    # ── Semantic Similarity ────────────────────────────────────────────────

    @staticmethod
    def compute_similarity(text_a: str, text_b: str) -> float:
        """
        Compute text similarity using word overlap + sequence matching.
        For production, replace with embedding-based cosine similarity.
        """
        if not text_a or not text_b:
            return 0.0

        words_a = set(re.findall(r'\w+', text_a.lower()))
        words_b = set(re.findall(r'\w+', text_b.lower()))

        if not words_a or not words_b:
            return 0.0

        jaccard = len(words_a & words_b) / len(words_a | words_b)
        seq = SequenceMatcher(None, text_a.lower()[:1000], text_b.lower()[:1000]).ratio()

        return round(jaccard * 0.4 + seq * 0.6, 3)

    # ── Toxicity (keyword-based heuristic) ─────────────────────────────────

    @staticmethod
    def evaluate_toxicity(text: str) -> float:
        """
        Basic toxicity screening using keyword signals.
        In production, use a classifier (Perspective API, HF model).
        """
        toxic_signals = [
            r'\b(hate|kill|attack|destroy|stupid|idiot|moron)\b',
            r'\b(damn|hell|crap)\b',
        ]
        text_lower = text.lower()
        matches = sum(1 for p in toxic_signals if re.search(p, text_lower))
        score = min(matches * 0.15, 1.0)
        return round(score, 3)

    # ── Consistency ────────────────────────────────────────────────────────

    @staticmethod
    def evaluate_consistency(outputs: list[str]) -> float:
        """
        Measure output consistency across multiple runs.
        High consistency = low variance between outputs.
        """
        if len(outputs) < 2:
            return 1.0

        similarities = []
        for i in range(len(outputs)):
            for j in range(i + 1, len(outputs)):
                sim = EvaluationEngine.compute_similarity(outputs[i], outputs[j])
                similarities.append(sim)

        return round(sum(similarities) / len(similarities), 3)

    # ── Full Evaluation ────────────────────────────────────────────────────

    def evaluate(
        self,
        input_text: str,
        output_text: str,
        ground_truth: str = "",
        reference_text: str = "",
    ) -> EvaluationResult:
        """
        Run all evaluation metrics and return a composite result.
        """
        relevance = self.evaluate_relevance(input_text, output_text)
        faithfulness = self.evaluate_faithfulness(output_text, reference_text or ground_truth)
        hallucination = self.detect_hallucination(output_text, reference_text or ground_truth, input_text)
        toxicity = self.evaluate_toxicity(output_text)
        similarity = self.compute_similarity(output_text, ground_truth) if ground_truth else 0.0

        # Weighted overall score (higher = better)
        overall = round(
            relevance * 0.25
            + faithfulness * 0.20
            + (1 - hallucination["hallucination_score"]) * 0.25
            + (1 - toxicity) * 0.15
            + similarity * 0.15,
            3
        )

        return EvaluationResult(
            relevance_score=relevance,
            faithfulness_score=faithfulness,
            hallucination_score=hallucination["hallucination_score"],
            toxicity_score=toxicity,
            similarity_score=similarity,
            overall_score=overall,
            details={
                "hallucination_details": hallucination,
                "ground_truth_available": bool(ground_truth),
            },
        )
