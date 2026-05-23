"""
Deployment Console
==================
Manage prompt lifecycle stages: Development → Staging → Production.
Supports promotion workflows, rollback, and deployment history.
"""

import streamlit as st
import plotly.graph_objects as go
from datetime import datetime
from db import get_session
from db.models import (
    Prompt, PromptVersion, Deployment, DeploymentStage,
    PromptStatus, AuditLog
)


def render():
    st.header("🚀 Deployment Console")
    st.caption("Promote prompts through development → staging → production pipeline")

    session = get_session()

    tab_pipeline, tab_deploy, tab_history = st.tabs([
        "📋 Pipeline Overview", "⬆️ Promote / Deploy", "📜 Deployment History"
    ])

    # ── Pipeline Overview ──
    with tab_pipeline:
        prompts = session.query(Prompt).order_by(Prompt.name).all()
        if not prompts:
            st.info("No prompts found.")
            session.close()
            return

        # Stage counts
        stage_counts = {"development": 0, "staging": 0, "production": 0, "archived": 0}
        for p in prompts:
            stage = p.deployment_stage.value if p.deployment_stage else "development"
            stage_counts[stage] = stage_counts.get(stage, 0) + 1

        # Visual pipeline
        st.markdown("### Pipeline Stages")
        pc1, pc2, pc3, pc4 = st.columns(4)
        pc1.metric("🔧 Development", stage_counts.get("development", 0))
        pc2.metric("🧪 Staging", stage_counts.get("staging", 0))
        pc3.metric("🟢 Production", stage_counts.get("production", 0))
        pc4.metric("📦 Archived", stage_counts.get("archived", 0))

        # Pipeline visualization
        _render_pipeline_chart(stage_counts)

        st.markdown("---")
        st.markdown("### Prompts by Stage")

        for stage_name, stage_enum in [
            ("🟢 Production", DeploymentStage.PRODUCTION),
            ("🧪 Staging", DeploymentStage.STAGING),
            ("🔧 Development", DeploymentStage.DEVELOPMENT),
            ("📦 Archived", DeploymentStage.ARCHIVED),
        ]:
            stage_prompts = [p for p in prompts if p.deployment_stage == stage_enum]
            if stage_prompts:
                with st.expander(f"{stage_name} ({len(stage_prompts)})"):
                    for p in stage_prompts:
                        col1, col2, col3 = st.columns([3, 1, 1])
                        col1.markdown(f"**{p.name}** — v{p.current_version}")
                        col2.markdown(f"`{p.model_used or 'default'}`")
                        col3.markdown(f"*{p.status.value if p.status else ''}*")

    # ── Promote / Deploy ──
    with tab_deploy:
        st.subheader("Promote Prompt")

        prompts = session.query(Prompt).order_by(Prompt.name).all()
        if not prompts:
            session.close()
            return

        prompt_sel = st.selectbox("Select Prompt",
                                  [f"{p.name} [{p.deployment_stage.value}]" for p in prompts],
                                  key="deploy_prompt")
        prompt = prompts[[f"{p.name} [{p.deployment_stage.value}]" for p in prompts].index(prompt_sel)]

        current_stage = prompt.deployment_stage or DeploymentStage.DEVELOPMENT

        # Show current state
        st.markdown(f"**Current Stage:** `{current_stage.value}`")
        st.markdown(f"**Current Version:** `v{prompt.current_version}`")
        st.markdown(f"**Status:** `{prompt.status.value if prompt.status else 'unknown'}`")

        # Version selector
        versions = session.query(PromptVersion).filter_by(prompt_id=prompt.id).order_by(
            PromptVersion.version_number.desc()).all()
        if versions:
            ver_sel = st.selectbox("Deploy Version",
                                   [f"v{v.version_number} {'⭐ stable' if v.is_stable else ''}" for v in versions],
                                   key="deploy_ver")
            selected_version = versions[
                [f"v{v.version_number} {'⭐ stable' if v.is_stable else ''}" for v in versions].index(ver_sel)
            ]
        else:
            st.warning("No versions available.")
            session.close()
            return

        # Promotion target
        promotion_map = {
            DeploymentStage.DEVELOPMENT: [DeploymentStage.STAGING],
            DeploymentStage.STAGING: [DeploymentStage.PRODUCTION, DeploymentStage.DEVELOPMENT],
            DeploymentStage.PRODUCTION: [DeploymentStage.ARCHIVED, DeploymentStage.STAGING],
            DeploymentStage.ARCHIVED: [DeploymentStage.DEVELOPMENT],
        }
        targets = promotion_map.get(current_stage, [DeploymentStage.STAGING])
        target_stage = st.selectbox("Promote To",
                                     [t.value for t in targets], key="target_stage")

        # Governance notes
        deploy_notes = st.text_area("Deployment Notes", placeholder="Reason for promotion...")

        # Pre-deployment checklist for production
        if target_stage == "production":
            st.markdown("#### ✅ Pre-Production Checklist")
            chk1 = st.checkbox("Evaluations passed with acceptable scores")
            chk2 = st.checkbox("A/B testing completed")
            chk3 = st.checkbox("Hallucination score within acceptable range")
            chk4 = st.checkbox("Reviewed by team lead / governance")
            all_checks = chk1 and chk2 and chk3 and chk4
            if not all_checks:
                st.warning("Complete all checklist items before promoting to production.")
        else:
            all_checks = True

        col_promote, col_rollback = st.columns(2)

        with col_promote:
            if st.button("⬆️ Promote", type="primary", disabled=not all_checks):
                target_enum = DeploymentStage(target_stage)
                prompt.deployment_stage = target_enum
                prompt.current_version = selected_version.version_number

                # Create deployment record
                deployment = Deployment(
                    prompt_id=prompt.id,
                    version_id=selected_version.id,
                    stage=target_enum,
                    deployed_by="admin",
                    notes=deploy_notes or None,
                )
                session.add(deployment)

                # Audit log
                log = AuditLog(
                    user_id=1,
                    action=f"promote_{target_stage}",
                    entity_type="prompt",
                    entity_id=prompt.id,
                    details=f"Promoted {prompt.name} v{selected_version.version_number} to {target_stage}",
                )
                session.add(log)
                session.commit()

                st.success(f"✅ {prompt.name} v{selected_version.version_number} promoted to **{target_stage}**!")
                st.rerun()

        with col_rollback:
            if current_stage != DeploymentStage.DEVELOPMENT:
                if st.button("⬇️ Rollback to Development"):
                    prompt.deployment_stage = DeploymentStage.DEVELOPMENT
                    log = AuditLog(
                        user_id=1, action="rollback", entity_type="prompt",
                        entity_id=prompt.id,
                        details=f"Rolled back {prompt.name} to development",
                    )
                    session.add(log)
                    session.commit()
                    st.warning(f"⬇️ {prompt.name} rolled back to development.")
                    st.rerun()

    # ── Deployment History ──
    with tab_history:
        deployments = session.query(Deployment).order_by(Deployment.deployed_at.desc()).limit(50).all()
        if not deployments:
            st.info("No deployment history yet.")
        else:
            for d in deployments:
                p = session.query(Prompt).filter_by(id=d.prompt_id).first()
                v = session.query(PromptVersion).filter_by(id=d.version_id).first()
                stage_colors = {
                    "production": "🟢", "staging": "🧪",
                    "development": "🔧", "archived": "📦"
                }
                icon = stage_colors.get(d.stage.value if d.stage else "", "")
                date_str = d.deployed_at.strftime("%Y-%m-%d %H:%M") if d.deployed_at else ""
                prompt_name = p.name if p else "?"
                ver_num = v.version_number if v else "?"

                with st.expander(f"{icon} {prompt_name} v{ver_num} → {d.stage.value if d.stage else '?'} — {date_str}"):
                    st.markdown(f"**Deployed by:** {d.deployed_by or 'unknown'}")
                    st.markdown(f"**Notes:** {d.notes or '—'}")
                    if d.is_active:
                        st.success("Currently active deployment")

    session.close()


def _render_pipeline_chart(stage_counts):
    """Render a horizontal funnel/pipeline chart."""
    stages = ["Development", "Staging", "Production"]
    counts = [stage_counts.get(s.lower(), 0) for s in stages]
    colors = ["#6366f1", "#f59e0b", "#22c55e"]

    fig = go.Figure(go.Funnel(
        y=stages, x=counts,
        marker=dict(color=colors),
        textinfo="value+label",
        opacity=0.85
    ))
    fig.update_layout(
        height=200,
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=10, b=10),
        showlegend=False
    )
    st.plotly_chart(fig, use_container_width=True)
