"""
Dashboard Page
==============
Platform overview: key metrics, prompt stats, recent activity.
"""

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
from datetime import datetime, timedelta
import random

from db.models import Prompt, PromptVersion, Evaluation, TokenUsage, LatencyMetric, Experiment
from backend.services.monitoring_service import MonitoringService


def render_dashboard(session):
    st.markdown("## 🏠 Platform Dashboard")
    st.markdown("Real-time overview of your PromptOps environment.")
    st.markdown("---")

    monitoring = MonitoringService(session)

    # ── KPI Row ────────────────────────────────────────────────────────────
    total_prompts = session.query(Prompt).count()
    total_versions = session.query(PromptVersion).count()
    total_evals = session.query(Evaluation).count()
    total_experiments = session.query(Experiment).count()
    token_stats = monitoring.get_total_tokens(days=30)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Prompts", total_prompts)
    c2.metric("Total Versions", total_versions)
    c3.metric("Evaluations", total_evals)
    c4.metric("A/B Tests", total_experiments)
    c5.metric("Total Cost (30d)", f"${token_stats['total_cost']:.4f}")

    st.markdown("---")

    # ── Charts Row ─────────────────────────────────────────────────────────
    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("#### Prompt Status Distribution")
        prompts = session.query(Prompt).all()
        if prompts:
            status_counts = {}
            for p in prompts:
                s = p.status.value if p.status else "unknown"
                status_counts[s] = status_counts.get(s, 0) + 1

            fig = go.Figure(data=[go.Pie(
                labels=list(status_counts.keys()),
                values=list(status_counts.values()),
                hole=0.45,
                marker=dict(colors=["#6366f1", "#10b981", "#f59e0b", "#ef4444"]),
                textinfo="label+value",
            )])
            fig.update_layout(
                height=300, margin=dict(t=10, b=10, l=10, r=10),
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#d1d5db"),
                showlegend=False,
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No prompts yet. Create one in the Prompt Registry.")

    with col_right:
        st.markdown("#### Deployment Stages")
        if prompts:
            stage_counts = {}
            for p in prompts:
                s = p.deployment_stage.value if p.deployment_stage else "unknown"
                stage_counts[s] = stage_counts.get(s, 0) + 1

            fig = go.Figure(data=[go.Bar(
                x=list(stage_counts.keys()),
                y=list(stage_counts.values()),
                marker=dict(
                    color=["#3b82f6", "#f59e0b", "#10b981"],
                    line=dict(width=0),
                ),
                text=list(stage_counts.values()),
                textposition="auto",
            )])
            fig.update_layout(
                height=300, margin=dict(t=10, b=40, l=40, r=10),
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#d1d5db"),
                xaxis=dict(showgrid=False),
                yaxis=dict(showgrid=True, gridcolor="rgba(255,255,255,0.05)"),
            )
            st.plotly_chart(fig, use_container_width=True)

    # ── Recent Prompts Table ───────────────────────────────────────────────
    st.markdown("---")
    st.markdown("#### Recent Prompts")

    if prompts:
        df = pd.DataFrame([{
            "Name": p.name,
            "Category": p.category or "—",
            "Status": p.status.value if p.status else "—",
            "Stage": p.deployment_stage.value if p.deployment_stage else "—",
            "Version": f"v{p.current_version}",
            "Model": p.model_used or "—",
            "Updated": p.updated_at.strftime("%Y-%m-%d %H:%M") if p.updated_at else "—",
        } for p in prompts])
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("No prompts created yet.")

    # ── Simulated Activity Timeline ────────────────────────────────────────
    st.markdown("---")
    st.markdown("#### Activity Timeline (Demo)")

    # Generate sample activity data for visual demonstration
    dates = [datetime.now() - timedelta(days=i) for i in range(14, -1, -1)]
    rng = random.Random(42)
    activity = pd.DataFrame({
        "Date": dates,
        "Executions": [rng.randint(5, 50) for _ in dates],
        "Evaluations": [rng.randint(2, 25) for _ in dates],
        "Versions Created": [rng.randint(0, 5) for _ in dates],
    })

    fig = go.Figure()
    for col, color in [("Executions", "#6366f1"), ("Evaluations", "#10b981"), ("Versions Created", "#f59e0b")]:
        fig.add_trace(go.Scatter(
            x=activity["Date"], y=activity[col], mode="lines+markers",
            name=col, line=dict(color=color, width=2),
            marker=dict(size=5),
        ))
    fig.update_layout(
        height=300, margin=dict(t=10, b=40, l=40, r=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#d1d5db"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis=dict(showgrid=False),
        yaxis=dict(showgrid=True, gridcolor="rgba(255,255,255,0.05)"),
    )
    st.plotly_chart(fig, use_container_width=True)
