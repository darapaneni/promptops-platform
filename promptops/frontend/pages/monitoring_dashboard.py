"""
Monitoring Dashboard
====================
Real-time monitoring of token usage, costs, latency metrics,
and model utilization across the platform.
"""

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
from sqlalchemy import func
from db import get_session
from db.models import TokenUsage, LatencyMetric, Evaluation, Prompt, PromptVersion
from backend.services.monitoring_service import MonitoringService


def render():
    st.header("📡 Monitoring Dashboard")
    st.caption("Token consumption, cost analytics, and latency performance")

    session = get_session()
    monitor = MonitoringService(session)

    # ── Time Range Filter ──
    range_col, _ = st.columns([1, 3])
    with range_col:
        time_range = st.selectbox("Time Range", ["Last 24h", "Last 7 days", "Last 30 days", "All time"])

    now = datetime.utcnow()
    range_map = {
        "Last 24h": now - timedelta(hours=24),
        "Last 7 days": now - timedelta(days=7),
        "Last 30 days": now - timedelta(days=30),
        "All time": datetime(2000, 1, 1),
    }
    since = range_map[time_range]

    # ── Token Usage KPIs ──
    token_records = session.query(TokenUsage).filter(TokenUsage.recorded_at >= since).all()
    latency_records = session.query(LatencyMetric).filter(LatencyMetric.recorded_at >= since).all()

    total_input = sum(t.input_tokens or 0 for t in token_records)
    total_output = sum(t.output_tokens or 0 for t in token_records)
    total_tokens = sum(t.total_tokens or 0 for t in token_records)
    total_cost = sum(t.estimated_cost or 0 for t in token_records)
    avg_latency = (sum(l.latency_seconds or 0 for l in latency_records) / len(latency_records)) if latency_records else 0

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Tokens", f"{total_tokens:,}")
    c2.metric("Input Tokens", f"{total_input:,}")
    c3.metric("Output Tokens", f"{total_output:,}")
    c4.metric("Total Cost", f"${total_cost:.4f}")
    c5.metric("Avg Latency", f"{avg_latency:.3f}s")

    st.markdown("---")

    tab_tokens, tab_cost, tab_latency, tab_models = st.tabs([
        "🪙 Token Usage", "💰 Cost Analytics", "⏱️ Latency", "🤖 Model Usage"
    ])

    # ── Token Usage ──
    with tab_tokens:
        if token_records:
            # Token trend over time
            sorted_tokens = sorted(token_records, key=lambda t: t.recorded_at or now)
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=[t.recorded_at for t in sorted_tokens],
                y=[t.input_tokens or 0 for t in sorted_tokens],
                mode="lines", name="Input", stackgroup="one",
                line=dict(color="#6366f1")
            ))
            fig.add_trace(go.Scatter(
                x=[t.recorded_at for t in sorted_tokens],
                y=[t.output_tokens or 0 for t in sorted_tokens],
                mode="lines", name="Output", stackgroup="one",
                line=dict(color="#22d3ee")
            ))
            fig.update_layout(title="Token Usage Over Time", template="plotly_dark",
                              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              height=400, yaxis_title="Tokens", xaxis_title="Time")
            st.plotly_chart(fig, use_container_width=True)

            # Per-prompt token breakdown
            prompt_tokens = {}
            for t in token_records:
                pid = t.prompt_id or 0
                p = session.query(Prompt).filter_by(id=pid).first()
                name = p.name if p else f"Prompt #{pid}"
                prompt_tokens[name] = prompt_tokens.get(name, 0) + (t.total_tokens or 0)

            if prompt_tokens:
                fig2 = go.Figure(go.Bar(
                    x=list(prompt_tokens.keys()),
                    y=list(prompt_tokens.values()),
                    marker_color="#6366f1"
                ))
                fig2.update_layout(title="Tokens by Prompt", template="plotly_dark",
                                   paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                   height=350, yaxis_title="Total Tokens")
                st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("No token usage data in this time range. Execute prompts to generate data.")

    # ── Cost Analytics ──
    with tab_cost:
        if token_records:
            sorted_tokens = sorted(token_records, key=lambda t: t.recorded_at or now)

            # Cumulative cost
            running_cost = []
            cum = 0.0
            for t in sorted_tokens:
                cum += t.estimated_cost or 0
                running_cost.append(cum)

            fig = go.Figure(go.Scatter(
                x=[t.recorded_at for t in sorted_tokens],
                y=running_cost,
                mode="lines", fill="tozeroy",
                line=dict(color="#22c55e", width=2),
                fillcolor="rgba(34,197,94,0.15)"
            ))
            fig.update_layout(title="Cumulative Cost", template="plotly_dark",
                              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              height=350, yaxis_title="Cost ($)", xaxis_title="Time")
            st.plotly_chart(fig, use_container_width=True)

            # Cost by model
            model_cost = {}
            for t in token_records:
                m = t.model or "unknown"
                model_cost[m] = model_cost.get(m, 0) + (t.estimated_cost or 0)

            if model_cost:
                fig2 = go.Figure(go.Pie(
                    labels=list(model_cost.keys()),
                    values=list(model_cost.values()),
                    hole=0.4,
                    marker_colors=["#6366f1", "#22d3ee", "#f59e0b", "#22c55e", "#ef4444"]
                ))
                fig2.update_layout(title="Cost Distribution by Model", template="plotly_dark",
                                   paper_bgcolor="rgba(0,0,0,0)", height=350)
                st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("No cost data available.")

    # ── Latency ──
    with tab_latency:
        if latency_records:
            sorted_lat = sorted(latency_records, key=lambda l: l.recorded_at or now)

            # Latency over time with P95 line
            latencies = [l.latency_seconds or 0 for l in sorted_lat]
            p95 = sorted(latencies)[int(len(latencies) * 0.95)] if len(latencies) >= 2 else 0
            p99 = sorted(latencies)[int(len(latencies) * 0.99)] if len(latencies) >= 2 else 0

            mc1, mc2, mc3 = st.columns(3)
            mc1.metric("P50 Latency", f"{sorted(latencies)[len(latencies)//2]:.3f}s" if latencies else "—")
            mc2.metric("P95 Latency", f"{p95:.3f}s")
            mc3.metric("P99 Latency", f"{p99:.3f}s")

            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=[l.recorded_at for l in sorted_lat],
                y=latencies,
                mode="lines+markers", name="Latency",
                line=dict(color="#f59e0b", width=2),
                marker=dict(size=4)
            ))
            fig.add_hline(y=p95, line_dash="dash", line_color="#ef4444",
                          annotation_text=f"P95: {p95:.3f}s")
            fig.update_layout(title="Response Latency Over Time", template="plotly_dark",
                              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              height=400, yaxis_title="Latency (s)")
            st.plotly_chart(fig, use_container_width=True)

            # Latency distribution
            fig2 = go.Figure(go.Histogram(x=latencies, nbinsx=30,
                                           marker_color="#f59e0b", opacity=0.75))
            fig2.update_layout(title="Latency Distribution", template="plotly_dark",
                               paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                               height=300, xaxis_title="Latency (s)", yaxis_title="Count")
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("No latency data available.")

    # ── Model Usage ──
    with tab_models:
        model_usage = monitor.get_model_usage_breakdown()
        if model_usage:
            models = list(model_usage.keys())
            counts = [v["count"] for v in model_usage.values()]
            tokens = [v["total_tokens"] for v in model_usage.values()]
            costs = [v["total_cost"] for v in model_usage.values()]

            col1, col2 = st.columns(2)
            with col1:
                fig = go.Figure(go.Bar(x=models, y=counts, marker_color="#6366f1"))
                fig.update_layout(title="Execution Count by Model", template="plotly_dark",
                                  paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                  height=300)
                st.plotly_chart(fig, use_container_width=True)

            with col2:
                fig = go.Figure(go.Bar(x=models, y=tokens, marker_color="#22d3ee"))
                fig.update_layout(title="Total Tokens by Model", template="plotly_dark",
                                  paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                  height=300)
                st.plotly_chart(fig, use_container_width=True)

            # Efficiency: tokens per dollar
            efficiency = []
            for m in models:
                c = model_usage[m]["total_cost"]
                t = model_usage[m]["total_tokens"]
                efficiency.append(t / c if c > 0 else 0)

            fig3 = go.Figure(go.Bar(x=models, y=efficiency, marker_color="#22c55e"))
            fig3.update_layout(title="Efficiency (Tokens per Dollar)", template="plotly_dark",
                               paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                               height=300, yaxis_title="Tokens/$")
            st.plotly_chart(fig3, use_container_width=True)
        else:
            st.info("No model usage data yet.")

    session.close()
