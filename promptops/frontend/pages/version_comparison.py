"""
Version Comparison Page
=======================
Side-by-side comparison of prompt versions with diff highlighting,
metric comparison, and rollback capabilities.
"""

import streamlit as st
import difflib
import plotly.graph_objects as go
from datetime import datetime
from db import get_session
from db.models import Prompt, PromptVersion, Evaluation


def render():
    st.header("🔀 Version Comparison")
    st.caption("Compare prompt versions side-by-side with diff highlighting and metric analysis")

    session = get_session()

    # ── Prompt Selector ──
    prompts = session.query(Prompt).order_by(Prompt.name).all()
    if not prompts:
        st.info("No prompts found. Create prompts in the Prompt Registry first.")
        session.close()
        return

    prompt_map = {f"{p.name} (v{p.current_version})": p for p in prompts}
    selected = st.selectbox("Select Prompt", list(prompt_map.keys()))
    prompt = prompt_map[selected]

    versions = (
        session.query(PromptVersion)
        .filter_by(prompt_id=prompt.id)
        .order_by(PromptVersion.version_number)
        .all()
    )

    if len(versions) < 2:
        st.warning("Need at least 2 versions to compare. Create more versions in the Prompt Editor.")
        session.close()
        return

    # ── Version Selectors ──
    col1, col2 = st.columns(2)
    version_labels = [
        f"v{v.version_number} — {v.change_summary or 'No summary'}" for v in versions
    ]

    with col1:
        st.markdown("#### Version A (Base)")
        idx_a = st.selectbox("Select base version", range(len(versions)),
                             format_func=lambda i: version_labels[i], key="va")
    with col2:
        st.markdown("#### Version B (Compare)")
        default_b = min(idx_a + 1, len(versions) - 1)
        idx_b = st.selectbox("Select compare version", range(len(versions)),
                             format_func=lambda i: version_labels[i],
                             index=default_b, key="vb")

    va = versions[idx_a]
    vb = versions[idx_b]

    if va.id == vb.id:
        st.info("Select two different versions to compare.")
        session.close()
        return

    # ── Tabs ──
    tab_diff, tab_meta, tab_metrics = st.tabs(["📝 Template Diff", "📋 Metadata", "📊 Metrics"])

    # ── Template Diff ──
    with tab_diff:
        text_a = (va.template_text or "").splitlines(keepends=True)
        text_b = (vb.template_text or "").splitlines(keepends=True)

        diff = list(difflib.unified_diff(text_a, text_b,
                                         fromfile=f"v{va.version_number}",
                                         tofile=f"v{vb.version_number}",
                                         lineterm=""))

        if diff:
            diff_html = _render_diff_html(text_a, text_b, va.version_number, vb.version_number)
            st.markdown(diff_html, unsafe_allow_html=True)

            with st.expander("Raw unified diff"):
                st.code("\n".join(diff), language="diff")
        else:
            st.success("Templates are identical.")

        # System prompt diff
        sp_a = (va.system_prompt or "").strip()
        sp_b = (vb.system_prompt or "").strip()
        if sp_a != sp_b:
            st.markdown("---")
            st.markdown("##### System Prompt Changes")
            c1, c2 = st.columns(2)
            with c1:
                st.text_area(f"v{va.version_number} System Prompt", sp_a, height=120, disabled=True)
            with c2:
                st.text_area(f"v{vb.version_number} System Prompt", sp_b, height=120, disabled=True)

    # ── Metadata Comparison ──
    with tab_meta:
        rows = [
            ("Version", f"v{va.version_number}", f"v{vb.version_number}"),
            ("Model", va.model_used or "—", vb.model_used or "—"),
            ("Temperature", str(va.temperature), str(vb.temperature)),
            ("Stable", "✅" if va.is_stable else "❌", "✅" if vb.is_stable else "❌"),
            ("Created", va.created_at.strftime("%Y-%m-%d %H:%M") if va.created_at else "—",
             vb.created_at.strftime("%Y-%m-%d %H:%M") if vb.created_at else "—"),
            ("Change Summary", va.change_summary or "—", vb.change_summary or "—"),
        ]

        html = "<table style='width:100%;border-collapse:collapse;'>"
        html += "<tr><th style='text-align:left;padding:8px;border-bottom:2px solid #555;'>Field</th>"
        html += f"<th style='padding:8px;border-bottom:2px solid #555;'>v{va.version_number}</th>"
        html += f"<th style='padding:8px;border-bottom:2px solid #555;'>v{vb.version_number}</th></tr>"
        for field, val_a, val_b in rows:
            highlight = " style='background:rgba(255,200,0,0.1);'" if val_a != val_b else ""
            html += f"<tr{highlight}><td style='padding:8px;border-bottom:1px solid #333;'>{field}</td>"
            html += f"<td style='padding:8px;border-bottom:1px solid #333;text-align:center;'>{val_a}</td>"
            html += f"<td style='padding:8px;border-bottom:1px solid #333;text-align:center;'>{val_b}</td></tr>"
        html += "</table>"
        st.markdown(html, unsafe_allow_html=True)

    # ── Metric Comparison ──
    with tab_metrics:
        evals_a = session.query(Evaluation).filter_by(version_id=va.id).all()
        evals_b = session.query(Evaluation).filter_by(version_id=vb.id).all()

        if not evals_a and not evals_b:
            st.info("No evaluations found for either version. Run evaluations in the Prompt Editor first.")
        else:
            def _avg(evals, field):
                vals = [getattr(e, field) for e in evals if getattr(e, field) is not None]
                return sum(vals) / len(vals) if vals else None

            metrics = [
                ("Relevance", "relevance_score"),
                ("Faithfulness", "faithfulness_score"),
                ("Hallucination", "hallucination_score"),
                ("Toxicity", "toxicity_score"),
                ("Consistency", "consistency_score"),
                ("Similarity", "similarity_score"),
            ]

            labels, vals_a, vals_b = [], [], []
            for label, field in metrics:
                a_val = _avg(evals_a, field)
                b_val = _avg(evals_b, field)
                if a_val is not None or b_val is not None:
                    labels.append(label)
                    vals_a.append(a_val or 0)
                    vals_b.append(b_val or 0)

            if labels:
                fig = go.Figure()
                fig.add_trace(go.Bar(name=f"v{va.version_number}", x=labels, y=vals_a,
                                     marker_color="#6366f1"))
                fig.add_trace(go.Bar(name=f"v{vb.version_number}", x=labels, y=vals_b,
                                     marker_color="#22d3ee"))
                fig.update_layout(barmode="group", height=400,
                                  title="Average Evaluation Scores",
                                  yaxis_title="Score",
                                  template="plotly_dark",
                                  paper_bgcolor="rgba(0,0,0,0)",
                                  plot_bgcolor="rgba(0,0,0,0)")
                st.plotly_chart(fig, use_container_width=True)

            # Cost / latency comparison
            cost_metrics = [
                ("Avg Latency (s)", "latency_ms"),
                ("Total Tokens", "total_tokens"),
                ("Cost ($)", "cost"),
            ]
            c1, c2, c3 = st.columns(3)
            for col, (label, field) in zip([c1, c2, c3], cost_metrics):
                a_val = _avg(evals_a, field)
                b_val = _avg(evals_b, field)
                with col:
                    display_a = f"{a_val:.4f}" if a_val else "—"
                    display_b = f"{b_val:.4f}" if b_val else "—"
                    st.metric(label, f"A: {display_a} | B: {display_b}")

    # ── Rollback Action ──
    st.markdown("---")
    st.subheader("🔄 Rollback")
    st.caption("Promote an older version to become the active version")
    rollback_target = st.selectbox("Promote version",
                                   range(len(versions)),
                                   format_func=lambda i: version_labels[i],
                                   key="rollback")
    if st.button("⬆️ Promote to Active", type="primary"):
        target = versions[rollback_target]
        prompt.current_version = target.version_number
        session.commit()
        st.success(f"Promoted v{target.version_number} to active version!")
        st.rerun()

    session.close()


def _render_diff_html(lines_a, lines_b, vnum_a, vnum_b):
    """Render a side-by-side diff as HTML."""
    matcher = difflib.SequenceMatcher(None,
                                      [l.strip() for l in lines_a],
                                      [l.strip() for l in lines_b])

    html = """<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
    <div><strong style="color:#6366f1;">v{va}</strong></div>
    <div><strong style="color:#22d3ee;">v{vb}</strong></div>""".format(va=vnum_a, vb=vnum_b)

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for line in lines_a[i1:i2]:
                escaped = line.strip().replace("<", "&lt;").replace(">", "&gt;")
                html += f'<div style="padding:2px 8px;font-family:monospace;font-size:13px;">{escaped}</div>'
                html += f'<div style="padding:2px 8px;font-family:monospace;font-size:13px;">{escaped}</div>'
        elif tag == "replace":
            for line in lines_a[i1:i2]:
                escaped = line.strip().replace("<", "&lt;").replace(">", "&gt;")
                html += f'<div style="padding:2px 8px;background:rgba(239,68,68,0.15);font-family:monospace;font-size:13px;border-left:3px solid #ef4444;">{escaped}</div>'
            for line in lines_b[j1:j2]:
                escaped = line.strip().replace("<", "&lt;").replace(">", "&gt;")
                html += f'<div style="padding:2px 8px;background:rgba(34,197,94,0.15);font-family:monospace;font-size:13px;border-left:3px solid #22c55e;">{escaped}</div>'
            # Pad columns
            diff_count = len(lines_a[i1:i2]) - len(lines_b[j1:j2])
            if diff_count > 0:
                for _ in range(diff_count):
                    html += '<div></div>'
            elif diff_count < 0:
                # Insert padding before the B column items
                pass  # simplified for readability
        elif tag == "delete":
            for line in lines_a[i1:i2]:
                escaped = line.strip().replace("<", "&lt;").replace(">", "&gt;")
                html += f'<div style="padding:2px 8px;background:rgba(239,68,68,0.15);font-family:monospace;font-size:13px;border-left:3px solid #ef4444;">{escaped}</div>'
                html += '<div style="padding:2px 8px;color:#666;">—</div>'
        elif tag == "insert":
            for line in lines_b[j1:j2]:
                escaped = line.strip().replace("<", "&lt;").replace(">", "&gt;")
                html += '<div style="padding:2px 8px;color:#666;">—</div>'
                html += f'<div style="padding:2px 8px;background:rgba(34,197,94,0.15);font-family:monospace;font-size:13px;border-left:3px solid #22c55e;">{escaped}</div>'

    html += "</div>"
    return html
