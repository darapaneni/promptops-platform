"""
A/B Testing Lab
================
Run controlled experiments comparing two prompt versions.
Supports same-input execution, metric comparison, and winner determination.
"""

import streamlit as st
import plotly.graph_objects as go
import time
from db import get_session
from db.models import Prompt, PromptVersion, Experiment, ExperimentStatus
from backend.services.ab_testing_engine import ABTestingEngine
from backend.services.execution_engine import PromptExecutionEngine
from backend.services.evaluation_engine import EvaluationEngine
from configs.settings import get_settings


def render():
    st.header("🧪 A/B Testing Lab")
    st.caption("Compare two prompt versions head-to-head with identical inputs")

    session = get_session()
    settings = get_settings()
    exec_engine = PromptExecutionEngine(settings)
    eval_engine = EvaluationEngine(settings)
    ab_engine = ABTestingEngine(exec_engine, eval_engine)

    prompts = session.query(Prompt).order_by(Prompt.name).all()
    if not prompts:
        st.info("Create prompts first in the Prompt Registry.")
        session.close()
        return

    tab_run, tab_history = st.tabs(["🚀 New Experiment", "📜 Experiment History"])

    # ── Run New Experiment ──
    with tab_run:
        st.subheader("Configure Experiment")

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("##### Prompt A")
            prompt_a_sel = st.selectbox("Prompt A", [p.name for p in prompts], key="pa")
            prompt_a = next(p for p in prompts if p.name == prompt_a_sel)
            versions_a = session.query(PromptVersion).filter_by(prompt_id=prompt_a.id).order_by(PromptVersion.version_number).all()
            if versions_a:
                va_idx = st.selectbox("Version A", range(len(versions_a)),
                                      format_func=lambda i: f"v{versions_a[i].version_number}", key="va_ab")
                va = versions_a[va_idx]
            else:
                st.warning("No versions for Prompt A")
                va = None

        with col2:
            st.markdown("##### Prompt B")
            prompt_b_sel = st.selectbox("Prompt B", [p.name for p in prompts], key="pb")
            prompt_b = next(p for p in prompts if p.name == prompt_b_sel)
            versions_b = session.query(PromptVersion).filter_by(prompt_id=prompt_b.id).order_by(PromptVersion.version_number).all()
            if versions_b:
                vb_idx = st.selectbox("Version B", range(len(versions_b)),
                                      format_func=lambda i: f"v{versions_b[i].version_number}", key="vb_ab")
                vb = versions_b[vb_idx]
            else:
                st.warning("No versions for Prompt B")
                vb = None

        st.markdown("---")
        test_input = st.text_area("Test Input", placeholder="Enter the input to test both prompts with...",
                                  height=100)
        ground_truth = st.text_area("Ground Truth (optional)", placeholder="Expected correct output...",
                                    height=80)

        experiment_name = st.text_input("Experiment Name",
                                        value=f"{prompt_a_sel}_vs_{prompt_b_sel}_{int(time.time()) % 10000}")

        if st.button("🏁 Run A/B Test", type="primary", disabled=(va is None or vb is None)):
            if not test_input.strip():
                st.error("Please provide test input.")
            else:
                with st.spinner("Running A/B test..."):
                    # Extract variables from input (simple: treat full input as {input})
                    variables = {"input": test_input.strip()}

                    result = ab_engine.run_ab_test(
                        template_a=va.template_text,
                        template_b=vb.template_text,
                        variables=variables,
                        ground_truth=ground_truth.strip() or None,
                        system_prompt_a=va.system_prompt,
                        system_prompt_b=vb.system_prompt,
                        model=va.model_used or "gpt-4o-mini",
                        temperature_a=va.temperature,
                        temperature_b=vb.temperature,
                    )

                # Save experiment
                experiment = Experiment(
                    name=experiment_name,
                    prompt_id=prompt_a.id,
                    version_a_id=va.id,
                    version_b_id=vb.id,
                    test_input=test_input.strip(),
                    output_a=result.output_a,
                    output_b=result.output_b,
                    score_a=result.score_a,
                    score_b=result.score_b,
                    winner=result.winner,
                    status=ExperimentStatus.COMPLETED,
                    metadata_json=str({
                        "latency_a": result.latency_a,
                        "latency_b": result.latency_b,
                        "tokens_a": result.tokens_a,
                        "tokens_b": result.tokens_b,
                        "cost_a": result.cost_a,
                        "cost_b": result.cost_b,
                        "similarity": result.similarity,
                    }),
                )
                session.add(experiment)
                session.commit()

                # ── Display Results ──
                st.success(f"A/B Test complete! Winner: **{result.winner}**")

                # Winner banner
                if result.winner == "A":
                    st.markdown("""<div style="padding:12px;background:linear-gradient(135deg,#6366f1,#8b5cf6);
                    border-radius:8px;text-align:center;font-size:18px;font-weight:bold;">
                    🏆 Version A Wins</div>""", unsafe_allow_html=True)
                elif result.winner == "B":
                    st.markdown("""<div style="padding:12px;background:linear-gradient(135deg,#06b6d4,#22d3ee);
                    border-radius:8px;text-align:center;font-size:18px;font-weight:bold;">
                    🏆 Version B Wins</div>""", unsafe_allow_html=True)
                else:
                    st.markdown("""<div style="padding:12px;background:linear-gradient(135deg,#f59e0b,#fbbf24);
                    border-radius:8px;text-align:center;font-size:18px;font-weight:bold;color:#000;">
                    🤝 It's a Tie</div>""", unsafe_allow_html=True)

                st.markdown("")

                # Metrics comparison
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Latency A", f"{result.latency_a:.3f}s",
                          delta=f"{result.latency_a - result.latency_b:+.3f}s",
                          delta_color="inverse")
                m2.metric("Latency B", f"{result.latency_b:.3f}s")
                m3.metric("Score A", f"{result.score_a:.2f}")
                m4.metric("Score B", f"{result.score_b:.2f}")

                m5, m6, m7, m8 = st.columns(4)
                m5.metric("Tokens A", result.tokens_a)
                m6.metric("Tokens B", result.tokens_b)
                m7.metric("Cost A", f"${result.cost_a:.5f}")
                m8.metric("Cost B", f"${result.cost_b:.5f}")

                st.metric("Cross-Similarity", f"{result.similarity:.2%}")

                # Outputs side by side
                st.markdown("---")
                st.subheader("Outputs")
                o1, o2 = st.columns(2)
                with o1:
                    st.markdown(f"**Version A** (Score: {result.score_a:.2f})")
                    st.text_area("Output A", result.output_a, height=200, disabled=True, key="out_a")
                with o2:
                    st.markdown(f"**Version B** (Score: {result.score_b:.2f})")
                    st.text_area("Output B", result.output_b, height=200, disabled=True, key="out_b")

                # Radar chart
                if result.details_a and result.details_b:
                    _render_radar(result.details_a, result.details_b)

    # ── Experiment History ──
    with tab_history:
        experiments = session.query(Experiment).order_by(Experiment.created_at.desc()).limit(50).all()
        if not experiments:
            st.info("No experiments recorded yet. Run an A/B test above.")
        else:
            for exp in experiments:
                with st.expander(f"🧪 {exp.name} — Winner: {exp.winner or '?'} — {exp.created_at.strftime('%Y-%m-%d %H:%M') if exp.created_at else ''}"):
                    st.markdown(f"**Status:** {exp.status.value if exp.status else 'unknown'}")
                    st.markdown(f"**Input:** {exp.test_input[:200] if exp.test_input else '—'}...")
                    c1, c2 = st.columns(2)
                    with c1:
                        st.markdown(f"**Score A:** {exp.score_a:.2f}" if exp.score_a else "**Score A:** —")
                        st.text_area("Output A", exp.output_a or "—", height=120, disabled=True,
                                     key=f"hist_a_{exp.id}")
                    with c2:
                        st.markdown(f"**Score B:** {exp.score_b:.2f}" if exp.score_b else "**Score B:** —")
                        st.text_area("Output B", exp.output_b or "—", height=120, disabled=True,
                                     key=f"hist_b_{exp.id}")

    session.close()


def _render_radar(details_a: dict, details_b: dict):
    """Render a radar/spider chart comparing evaluation details."""
    categories = list(set(list(details_a.keys()) + list(details_b.keys())))
    categories = [c for c in categories if isinstance(details_a.get(c, 0), (int, float))]

    if len(categories) < 3:
        return

    vals_a = [details_a.get(c, 0) for c in categories]
    vals_b = [details_b.get(c, 0) for c in categories]

    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(r=vals_a + [vals_a[0]], theta=categories + [categories[0]],
                                   fill="toself", name="Version A",
                                   line_color="#6366f1", fillcolor="rgba(99,102,241,0.2)"))
    fig.add_trace(go.Scatterpolar(r=vals_b + [vals_b[0]], theta=categories + [categories[0]],
                                   fill="toself", name="Version B",
                                   line_color="#22d3ee", fillcolor="rgba(34,211,238,0.2)"))
    fig.update_layout(polar=dict(bgcolor="rgba(0,0,0,0)",
                                  radialaxis=dict(visible=True, range=[0, 1])),
                      showlegend=True, height=400, title="Evaluation Radar",
                      paper_bgcolor="rgba(0,0,0,0)",
                      template="plotly_dark")
    st.plotly_chart(fig, use_container_width=True)
