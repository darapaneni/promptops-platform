"""
Prompt Editor Page
==================
Interactive prompt editor with execution, versioning, and evaluation.
"""

import streamlit as st
import json
import re
from datetime import datetime

from backend.services.prompt_registry import PromptRegistry
from backend.services.execution_engine import PromptExecutionEngine
from backend.services.evaluation_engine import EvaluationEngine
from backend.services.monitoring_service import MonitoringService


def render_editor(session, api_key: str = ""):
    st.markdown("## ✏️ Prompt Editor")
    st.markdown("Edit, execute, and evaluate prompts in real time.")
    st.markdown("---")

    registry = PromptRegistry(session)
    executor = PromptExecutionEngine(api_key=api_key)
    evaluator = EvaluationEngine()
    monitoring = MonitoringService(session)

    # ── Prompt Selection ───────────────────────────────────────────────────
    prompts = registry.list_prompts()
    if not prompts:
        st.warning("No prompts found. Create one in the Prompt Registry first.")
        return

    prompt_options = {f"{p.name} (v{p.current_version})": p.id for p in prompts}
    selected_label = st.selectbox("Select Prompt", list(prompt_options.keys()))
    selected_id = prompt_options[selected_label]
    prompt = registry.get_prompt(selected_id)
    versions = registry.get_versions(selected_id)
    latest = versions[0] if versions else None

    if not latest:
        st.error("No versions found for this prompt.")
        return

    # ── Version selector ───────────────────────────────────────────────────
    version_options = {f"v{v.version_number} {'⭐' if v.is_stable else ''}": v.id for v in versions}
    selected_version_label = st.selectbox("Version", list(version_options.keys()))
    selected_version_id = version_options[selected_version_label]
    current_version = registry.get_version(selected_version_id)

    # ── Editor Area ────────────────────────────────────────────────────────
    tab_edit, tab_execute, tab_new_version = st.tabs(["📝 Edit & View", "▶️ Execute", "🔖 New Version"])

    with tab_edit:
        ec1, ec2 = st.columns([2, 1])

        with ec1:
            st.markdown("#### Prompt Template")
            template = st.text_area(
                "Template",
                value=current_version.template,
                height=250,
                key="editor_template",
                label_visibility="collapsed",
            )

            st.markdown("#### System Prompt")
            system_prompt = st.text_area(
                "System",
                value=current_version.system_prompt or "",
                height=100,
                key="editor_system",
                label_visibility="collapsed",
            )

        with ec2:
            st.markdown("#### Metadata")
            st.markdown(f"**Prompt ID:** `{prompt.id}`")
            st.markdown(f"**Version:** v{current_version.version_number}")
            st.markdown(f"**Model:** {current_version.model}")
            st.markdown(f"**Temperature:** {current_version.temperature}")
            st.markdown(f"**Stable:** {'✅ Yes' if current_version.is_stable else '❌ No'}")
            st.markdown(f"**Created:** {current_version.created_at.strftime('%Y-%m-%d %H:%M')}")

            if current_version.change_summary:
                st.markdown(f"**Change Summary:** {current_version.change_summary}")

            # Detected variables
            variables = re.findall(r'\{(\w+)\}', template)
            if variables:
                st.markdown(f"**Variables:** {', '.join(f'`{v}`' for v in set(variables))}")

            # Mark stable
            if not current_version.is_stable:
                if st.button("⭐ Mark as Stable"):
                    registry.mark_stable(current_version.id)
                    st.success("Marked as stable version")
                    st.rerun()

    with tab_execute:
        st.markdown("#### Execute Prompt")

        # Variable inputs
        variables = list(set(re.findall(r'\{(\w+)\}', template)))
        var_values = {}
        if variables:
            st.markdown("**Fill in Variables:**")
            for var in variables:
                var_values[var] = st.text_area(f"`{{{var}}}`", key=f"var_{var}", height=80)

        # Execution settings
        sc1, sc2, sc3 = st.columns(3)
        with sc1:
            exec_model = st.selectbox("Model", ["gpt-4o-mini", "gpt-4o", "gpt-4", "gpt-3.5-turbo"], key="exec_model")
        with sc2:
            exec_temp = st.slider("Temperature", 0.0, 2.0, current_version.temperature, 0.1, key="exec_temp")
        with sc3:
            exec_max_tokens = st.number_input("Max Tokens", 64, 4096, 1024, key="exec_max_tokens")

        # Ground truth for evaluation
        ground_truth = st.text_area("Ground Truth (optional, for evaluation)", key="ground_truth", height=80)

        if st.button("▶️ Run Prompt", type="primary"):
            with st.spinner("Executing prompt..."):
                result = executor.execute(
                    template=template,
                    variables=var_values,
                    system_prompt=system_prompt,
                    model=exec_model,
                    temperature=exec_temp,
                    max_tokens=exec_max_tokens,
                )

            if result.success:
                st.markdown("#### Output")
                st.markdown(result.output)

                # Metrics
                st.markdown("---")
                st.markdown("#### Execution Metrics")
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Latency", f"{result.latency_ms:.0f} ms")
                m2.metric("Input Tokens", result.input_tokens)
                m3.metric("Output Tokens", result.output_tokens)
                m4.metric("Cost", f"${result.estimated_cost:.6f}")

                # Evaluation
                st.markdown("---")
                st.markdown("#### Evaluation Scores")

                rendered_input = template.format(**var_values) if var_values else template
                eval_result = evaluator.evaluate(
                    input_text=rendered_input,
                    output_text=result.output,
                    ground_truth=ground_truth,
                )

                e1, e2, e3, e4, e5 = st.columns(5)
                e1.metric("Relevance", f"{eval_result.relevance_score:.3f}")
                e2.metric("Hallucination", f"{eval_result.hallucination_score:.3f}")
                e3.metric("Faithfulness", f"{eval_result.faithfulness_score:.3f}")
                e4.metric("Toxicity", f"{eval_result.toxicity_score:.3f}")
                e5.metric("Overall", f"{eval_result.overall_score:.3f}")

                # Record metrics
                try:
                    monitoring.record_token_usage(
                        prompt.id, current_version.id, exec_model,
                        result.input_tokens, result.output_tokens, result.estimated_cost,
                    )
                    monitoring.record_latency(
                        prompt.id, current_version.id, exec_model, result.latency_ms,
                    )
                    monitoring.record_evaluation(
                        prompt.id, current_version.id, rendered_input,
                        result.output, exec_model, result.latency_ms,
                        result.input_tokens, result.output_tokens, result.estimated_cost,
                        eval_result, ground_truth,
                    )
                except Exception as e:
                    st.warning(f"Metrics recording error: {e}")
            else:
                st.error(f"Execution failed: {result.error}")

    with tab_new_version:
        st.markdown("#### Create New Version")
        st.markdown(f"Current version: **v{current_version.version_number}** → New version: **v{current_version.version_number + 1}**")

        new_template = st.text_area(
            "Updated Template",
            value=current_version.template,
            height=200,
            key="new_version_template",
        )
        new_system = st.text_area(
            "Updated System Prompt",
            value=current_version.system_prompt or "",
            height=100,
            key="new_version_system",
        )

        nv1, nv2 = st.columns(2)
        with nv1:
            new_model = st.selectbox("Model", ["gpt-4o-mini", "gpt-4o", "gpt-4", "gpt-3.5-turbo"], key="new_v_model")
            new_temp = st.slider("Temperature", 0.0, 2.0, current_version.temperature, 0.1, key="new_v_temp")
        with nv2:
            change_summary = st.text_area("Change Summary", placeholder="What changed in this version?", key="change_summary")

        if st.button("🔖 Create Version", type="primary"):
            if new_template.strip() == current_version.template.strip() and new_system.strip() == (current_version.system_prompt or "").strip():
                st.warning("No changes detected. Modify the template or system prompt before creating a new version.")
            else:
                try:
                    new_version = registry.create_version(
                        prompt_id=prompt.id,
                        template=new_template,
                        system_prompt=new_system,
                        temperature=new_temp,
                        model=new_model,
                        change_summary=change_summary,
                    )
                    st.success(f"✅ Version v{new_version.version_number} created!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Error: {e}")
