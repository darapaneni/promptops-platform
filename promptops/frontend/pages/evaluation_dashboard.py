"""
Evaluation Dashboard
====================
Analytics view of all evaluation data across prompts and versions.
Charts for quality trends, hallucination tracking, and model comparison.
"""

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
from sqlalchemy import func
from db import get_session
from db.models import Prompt, PromptVersion, Evaluation, HallucinationScore, RiskLevel


def render():
    st.header("📊 Evaluation Dashboard")
    st.caption("Comprehensive analytics across all prompt evaluations")

    session = get_session()

    evals = session.query(Evaluation).all()
    if not evals:
        st.info("No evaluation data yet. Run evaluations in the Prompt Editor or A/B Testing Lab.")
        session.close()
        return

    # ── KPI Row ──
    total_evals = len(evals)
    avg_relevance = _safe_avg([e.relevance_score for e in evals])
    avg_hallucination = _safe_avg([e.hallucination_score for e in evals])
    avg_faithfulness = _safe_avg([e.faithfulness_score for e in evals])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Evaluations", total_evals)
    c2.metric("Avg Relevance", f"{avg_relevance:.2f}" if avg_relevance else "—")
    c3.metric("Avg Hallucination", f"{avg_hallucination:.2f}" if avg_hallucination else "—",
              delta_color="inverse")
    c4.metric("Avg Faithfulness", f"{avg_faithfulness:.2f}" if avg_faithfulness else "—")

    st.markdown("---")

    tab_quality, tab_hallucination, tab_models, tab_detail = st.tabs([
        "📈 Quality Trends", "🔍 Hallucination Analysis", "🤖 Model Comparison", "📋 Detail View"
    ])

    # ── Quality Trends ──
    with tab_quality:
        # Score distribution
        scores_data = []
        for e in evals:
            if e.relevance_score is not None:
                scores_data.append({"Metric": "Relevance", "Score": e.relevance_score})
            if e.faithfulness_score is not None:
                scores_data.append({"Metric": "Faithfulness", "Score": e.faithfulness_score})
            if e.consistency_score is not None:
                scores_data.append({"Metric": "Consistency", "Score": e.consistency_score})
            if e.similarity_score is not None:
                scores_data.append({"Metric": "Similarity", "Score": e.similarity_score})

        if scores_data:
            fig = px.box(scores_data, x="Metric", y="Score", color="Metric",
                         title="Score Distribution by Metric",
                         color_discrete_sequence=["#6366f1", "#22d3ee", "#f59e0b", "#22c55e"])
            fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                              plot_bgcolor="rgba(0,0,0,0)", height=400, showlegend=False)
            st.plotly_chart(fig, use_container_width=True)

        # Quality over time
        dated = [e for e in evals if e.evaluated_at and e.relevance_score is not None]
        if dated:
            dated.sort(key=lambda e: e.evaluated_at)
            fig2 = go.Figure()
            fig2.add_trace(go.Scatter(
                x=[e.evaluated_at for e in dated],
                y=[e.relevance_score for e in dated],
                mode="lines+markers", name="Relevance",
                line=dict(color="#6366f1", width=2)
            ))
            faith_dated = [e for e in dated if e.faithfulness_score is not None]
            if faith_dated:
                fig2.add_trace(go.Scatter(
                    x=[e.evaluated_at for e in faith_dated],
                    y=[e.faithfulness_score for e in faith_dated],
                    mode="lines+markers", name="Faithfulness",
                    line=dict(color="#22d3ee", width=2)
                ))
            fig2.update_layout(title="Quality Scores Over Time", template="plotly_dark",
                               paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                               height=350, yaxis_title="Score", xaxis_title="Date")
            st.plotly_chart(fig2, use_container_width=True)

    # ── Hallucination Analysis ──
    with tab_hallucination:
        hall_scores = session.query(HallucinationScore).all()

        if hall_scores:
            # Risk level distribution
            risk_counts = {}
            for h in hall_scores:
                level = h.risk_level.value if h.risk_level else "unknown"
                risk_counts[level] = risk_counts.get(level, 0) + 1

            risk_colors = {"low": "#22c55e", "medium": "#f59e0b", "high": "#ef4444", "critical": "#dc2626"}
            fig = go.Figure(go.Pie(
                labels=list(risk_counts.keys()),
                values=list(risk_counts.values()),
                marker_colors=[risk_colors.get(k, "#888") for k in risk_counts.keys()],
                hole=0.4
            ))
            fig.update_layout(title="Hallucination Risk Distribution", template="plotly_dark",
                              paper_bgcolor="rgba(0,0,0,0)", height=350)
            st.plotly_chart(fig, use_container_width=True)

            # Hallucination score histogram
            h_scores = [h.hallucination_score for h in hall_scores if h.hallucination_score is not None]
            if h_scores:
                fig2 = go.Figure(go.Histogram(x=h_scores, nbinsx=20,
                                               marker_color="#ef4444", opacity=0.75))
                fig2.update_layout(title="Hallucination Score Distribution",
                                   xaxis_title="Score", yaxis_title="Count",
                                   template="plotly_dark",
                                   paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                   height=300)
                st.plotly_chart(fig2, use_container_width=True)
        else:
            # Fall back to evaluation-level hallucination
            h_from_evals = [e.hallucination_score for e in evals if e.hallucination_score is not None]
            if h_from_evals:
                fig = go.Figure(go.Histogram(x=h_from_evals, nbinsx=20,
                                              marker_color="#ef4444", opacity=0.75))
                fig.update_layout(title="Hallucination Score Distribution (from Evaluations)",
                                  template="plotly_dark",
                                  paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                  height=350)
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("No hallucination data recorded yet.")

    # ── Model Comparison ──
    with tab_models:
        # Group evals by model
        model_data = {}
        for e in evals:
            version = session.query(PromptVersion).filter_by(id=e.version_id).first()
            model = (version.model_used if version and version.model_used else "unknown")
            if model not in model_data:
                model_data[model] = {"relevance": [], "latency": [], "cost": [], "tokens": []}
            if e.relevance_score is not None:
                model_data[model]["relevance"].append(e.relevance_score)
            if e.latency_ms is not None:
                model_data[model]["latency"].append(e.latency_ms)
            if e.cost is not None:
                model_data[model]["cost"].append(e.cost)
            if e.total_tokens is not None:
                model_data[model]["tokens"].append(e.total_tokens)

        if model_data:
            models = list(model_data.keys())
            avg_rel = [_safe_avg(model_data[m]["relevance"]) or 0 for m in models]
            avg_lat = [_safe_avg(model_data[m]["latency"]) or 0 for m in models]
            total_cost = [sum(model_data[m]["cost"]) for m in models]

            col1, col2 = st.columns(2)
            with col1:
                fig = go.Figure(go.Bar(x=models, y=avg_rel, marker_color="#6366f1"))
                fig.update_layout(title="Avg Relevance by Model", template="plotly_dark",
                                  paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                  height=300, yaxis_title="Relevance")
                st.plotly_chart(fig, use_container_width=True)

            with col2:
                fig = go.Figure(go.Bar(x=models, y=avg_lat, marker_color="#f59e0b"))
                fig.update_layout(title="Avg Latency by Model", template="plotly_dark",
                                  paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                  height=300, yaxis_title="Latency (s)")
                st.plotly_chart(fig, use_container_width=True)

            # Cost comparison
            fig3 = go.Figure(go.Bar(x=models, y=total_cost, marker_color="#22c55e"))
            fig3.update_layout(title="Total Cost by Model", template="plotly_dark",
                               paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                               height=300, yaxis_title="Cost ($)")
            st.plotly_chart(fig3, use_container_width=True)

    # ── Detail View ──
    with tab_detail:
        st.subheader("All Evaluations")

        # Filters
        fc1, fc2 = st.columns(2)
        with fc1:
            prompt_filter = st.selectbox("Filter by Prompt", ["All"] + [p.name for p in
                                         session.query(Prompt).all()], key="eval_pf")
        with fc2:
            sort_by = st.selectbox("Sort by", ["Date (newest)", "Relevance (highest)",
                                               "Hallucination (lowest)", "Cost (lowest)"])

        query = session.query(Evaluation)
        if prompt_filter != "All":
            p = session.query(Prompt).filter_by(name=prompt_filter).first()
            if p:
                version_ids = [v.id for v in session.query(PromptVersion).filter_by(prompt_id=p.id).all()]
                query = query.filter(Evaluation.version_id.in_(version_ids))

        if sort_by == "Date (newest)":
            query = query.order_by(Evaluation.evaluated_at.desc())
        elif sort_by == "Relevance (highest)":
            query = query.order_by(Evaluation.relevance_score.desc().nullslast())
        elif sort_by == "Hallucination (lowest)":
            query = query.order_by(Evaluation.hallucination_score.asc().nullslast())
        else:
            query = query.order_by(Evaluation.cost.asc().nullslast())

        filtered_evals = query.limit(100).all()

        for e in filtered_evals:
            version = session.query(PromptVersion).filter_by(id=e.version_id).first() if e.version_id else None
            prompt_obj = session.query(Prompt).filter_by(id=version.prompt_id).first() if version else None
            label = f"{prompt_obj.name if prompt_obj else '?'} v{version.version_number if version else '?'}"
            date_str = e.evaluated_at.strftime("%m/%d %H:%M") if e.evaluated_at else ""

            with st.expander(f"{label} — Rel: {e.relevance_score:.2f if e.relevance_score else '—'} — {date_str}"):
                mc1, mc2, mc3, mc4, mc5 = st.columns(5)
                mc1.metric("Relevance", f"{e.relevance_score:.2f}" if e.relevance_score else "—")
                mc2.metric("Faithfulness", f"{e.faithfulness_score:.2f}" if e.faithfulness_score else "—")
                mc3.metric("Hallucination", f"{e.hallucination_score:.2f}" if e.hallucination_score else "—")
                mc4.metric("Latency", f"{e.latency_ms:.3f}s" if e.latency_ms else "—")
                mc5.metric("Cost", f"${e.cost:.5f}" if e.cost else "—")

                if e.input_text:
                    st.markdown(f"**Input:** {e.input_text[:300]}")
                if e.output_text:
                    st.markdown(f"**Output:** {e.output_text[:300]}")

    session.close()


def _safe_avg(values):
    clean = [v for v in values if v is not None]
    return sum(clean) / len(clean) if clean else None
