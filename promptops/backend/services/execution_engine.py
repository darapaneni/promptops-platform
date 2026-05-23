"""
Prompt Execution Engine
=======================
Executes prompts against LLMs via LangChain.
Supports OpenAI GPT models and HuggingFace inference.
Tracks latency, token usage, and cost per execution.
"""

import time
import logging
from typing import Optional
from dataclasses import dataclass

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import SystemMessage, HumanMessage

from configs.settings import config

logger = logging.getLogger(__name__)


@dataclass
class ExecutionResult:
    """Structured result from a prompt execution."""
    output: str
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    latency_ms: float
    estimated_cost: float
    success: bool
    error: Optional[str] = None


class PromptExecutionEngine:
    """
    Core engine for executing prompts against LLMs.
    
    Educational Note:
    -----------------
    In production PromptOps, the execution engine is the bridge between
    your version-controlled prompt templates and live LLM inference.
    It captures all telemetry (tokens, latency, cost) needed for
    monitoring and evaluation.
    """

    SUPPORTED_MODELS = [
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4",
        "gpt-3.5-turbo",
    ]

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or config.OPENAI_API_KEY

    def execute(
        self,
        template: str,
        variables: dict = None,
        system_prompt: str = "",
        model: str = "gpt-4o-mini",
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> ExecutionResult:
        """
        Execute a prompt template with given variables against the specified model.
        
        Args:
            template:      Prompt template with {variable} placeholders
            variables:     Dict of variable values to fill in
            system_prompt: Optional system-level instruction
            model:         Model identifier
            temperature:   Sampling temperature (0-2)
            max_tokens:    Maximum response tokens
            
        Returns:
            ExecutionResult with output, metrics, and telemetry
        """
        variables = variables or {}
        
        # ── Render the template ──
        try:
            rendered = template.format(**variables) if variables else template
        except KeyError as e:
            return ExecutionResult(
                output="", model=model, input_tokens=0, output_tokens=0,
                total_tokens=0, latency_ms=0, estimated_cost=0,
                success=False, error=f"Missing variable: {e}"
            )

        # ── Simulate mode when no API key ──
        if not self.api_key:
            return self._simulate_execution(rendered, model)

        # ── Execute via LangChain ──
        try:
            llm = ChatOpenAI(
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                api_key=self.api_key,
            )

            messages = []
            if system_prompt:
                messages.append(SystemMessage(content=system_prompt))
            messages.append(HumanMessage(content=rendered))

            start = time.perf_counter()
            response = llm.invoke(messages)
            latency_ms = (time.perf_counter() - start) * 1000

            # Extract token usage from response metadata
            usage = getattr(response, "response_metadata", {}).get("token_usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)
            total_tokens = usage.get("total_tokens", input_tokens + output_tokens)

            cost = config.estimate_cost(model, input_tokens, output_tokens)

            return ExecutionResult(
                output=response.content,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                latency_ms=round(latency_ms, 2),
                estimated_cost=round(cost, 6),
                success=True,
            )

        except Exception as e:
            logger.error(f"Execution failed: {e}")
            return ExecutionResult(
                output="", model=model, input_tokens=0, output_tokens=0,
                total_tokens=0, latency_ms=0, estimated_cost=0,
                success=False, error=str(e),
            )

    def _simulate_execution(self, rendered: str, model: str) -> ExecutionResult:
        """
        Simulation mode for demo/teaching without an API key.
        Generates realistic-looking metrics.
        """
        import random
        import hashlib

        seed = int(hashlib.md5(rendered.encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)

        sim_output = (
            f"[Simulated Response]\n\n"
            f"This is a simulated response for the prompt:\n"
            f'"{rendered[:120]}..."\n\n'
            f"In production, this would be a real LLM response from {model}.\n"
            f"Connect your OpenAI API key to see live results."
        )
        inp_tok = len(rendered.split()) * 2
        out_tok = rng.randint(80, 300)
        latency = rng.uniform(200, 2500)

        return ExecutionResult(
            output=sim_output,
            model=model,
            input_tokens=inp_tok,
            output_tokens=out_tok,
            total_tokens=inp_tok + out_tok,
            latency_ms=round(latency, 2),
            estimated_cost=round(config.estimate_cost(model, inp_tok, out_tok), 6),
            success=True,
        )
