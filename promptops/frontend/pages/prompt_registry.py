"""
Prompt Registry Page
====================
Create, browse, filter, and manage prompt templates.
"""

import streamlit as st
import pandas as pd
from datetime import datetime

from backend.services.prompt_registry import PromptRegistry
from db.models import PromptStatus, DeploymentStage


def render_registry(session):
    st.markdown("## 📋 Prompt Registry")
    st.markdown("Central catalog of all prompt templates and their metadata.")
    st.markdown("---")

    registry = PromptRegistry(session)

    # ── Tabs ───────────────────────────────────────────────────────────────
    tab_browse, tab_create = st.tabs(["📁 Browse Prompts", "➕ Create Prompt"])

    # ── Browse ─────────────────────────────────────────────────────────────
    with tab_browse:
        # Filters
        fc1, fc2, fc3 = st.columns(3)
        with fc1:
            filter_status = st.selectbox("Status", ["All", "draft", "active", "archived", "deprecated"])
        with fc2:
            filter_category = st.selectbox("Category", ["All", "summarization", "question_answering", "coding", "general", "translation", "creative"])
        with fc3:
            search = st.text_input("🔍 Search by name")

        status_filter = None if filter_status == "All" else filter_status
        category_filter = None if filter_category == "All" else filter_category

        prompts = registry.list_prompts(status=status_filter, category=category_filter)

        if search:
            prompts = [p for p in prompts if search.lower() in p.name.lower()]

        if prompts:
            for p in prompts:
                with st.expander(f"**{p.name}** · v{p.current_version} · `{p.status.value}` · {p.deployment_stage.value}", expanded=False):
                    mc1, mc2, mc3, mc4 = st.columns(4)
                    mc1.markdown(f"**ID:** `{p.id}`")
                    mc2.markdown(f"**Type:** {p.prompt_type}")
                    mc3.markdown(f"**Category:** {p.category}")
                    mc4.markdown(f"**Model:** {p.model_used}")

                    if p.description:
                        st.markdown(f"**Description:** {p.description}")
                    if p.tags:
                        st.markdown(f"**Tags:** {', '.join(f'`{t}`' for t in p.tags)}")
                    if p.use_case:
                        st.markdown(f"**Use Case:** {p.use_case}")

                    # Show latest version template
                    versions = registry.get_versions(p.id)
                    if versions:
                        latest = versions[0]
                        st.markdown("**Latest Template:**")
                        st.code(latest.template, language="text")
                        if latest.system_prompt:
                            st.markdown("**System Prompt:**")
                            st.code(latest.system_prompt, language="text")

                    # Actions
                    ac1, ac2, ac3, ac4 = st.columns(4)
                    with ac1:
                        if p.status != PromptStatus.ACTIVE:
                            if st.button("✅ Activate", key=f"activate_{p.id}"):
                                registry.update_status(p.id, PromptStatus.ACTIVE)
                                st.rerun()
                    with ac2:
                        if p.status != PromptStatus.ARCHIVED:
                            if st.button("📦 Archive", key=f"archive_{p.id}"):
                                registry.update_status(p.id, PromptStatus.ARCHIVED)
                                st.rerun()
                    with ac3:
                        clone_name = st.text_input("Clone as", key=f"clone_name_{p.id}", placeholder="New name")
                        if st.button("📋 Clone", key=f"clone_{p.id}") and clone_name:
                            registry.clone_prompt(p.id, clone_name)
                            st.success(f"Cloned as '{clone_name}'")
                            st.rerun()
        else:
            st.info("No prompts match the current filters. Try adjusting them or create a new prompt.")

    # ── Create ─────────────────────────────────────────────────────────────
    with tab_create:
        st.markdown("#### Create a New Prompt")

        with st.form("create_prompt_form"):
            name = st.text_input("Prompt Name *", placeholder="e.g., Customer Email Responder")

            cc1, cc2 = st.columns(2)
            with cc1:
                prompt_type = st.selectbox("Prompt Type", ["completion", "chat", "instruction", "few-shot"])
                category = st.selectbox("Category", ["general", "summarization", "question_answering", "coding", "translation", "creative"])
                model = st.selectbox("Default Model", ["gpt-4o-mini", "gpt-4o", "gpt-4", "gpt-3.5-turbo"])
            with cc2:
                temperature = st.slider("Temperature", 0.0, 2.0, 0.7, 0.1)
                tags_str = st.text_input("Tags (comma-separated)", placeholder="production, qa, v1")
                use_case = st.text_input("Use Case", placeholder="Automated customer support responses")

            description = st.text_area("Description", placeholder="What does this prompt do?")
            system_prompt = st.text_area("System Prompt", placeholder="You are a helpful assistant...")
            template = st.text_area(
                "Prompt Template *",
                height=200,
                placeholder="Write your prompt here. Use {variable_name} for dynamic variables.\n\nExample:\nSummarize the following article:\n\n{article}\n\nProvide 3-5 bullet points.",
            )
            expected_output = st.text_area("Expected Output (for evaluation)", placeholder="Optional: describe what good output looks like")
            evaluation_criteria = st.text_area("Evaluation Criteria", placeholder="Optional: criteria for judging output quality")

            submitted = st.form_submit_button("🚀 Create Prompt", type="primary")

            if submitted:
                if not name or not template:
                    st.error("Name and Template are required.")
                else:
                    tags = [t.strip() for t in tags_str.split(",") if t.strip()] if tags_str else []
                    try:
                        prompt = registry.create_prompt(
                            name=name, template=template, description=description,
                            prompt_type=prompt_type, category=category, tags=tags,
                            system_prompt=system_prompt, model=model,
                            temperature=temperature, use_case=use_case,
                            expected_output=expected_output, evaluation_criteria=evaluation_criteria,
                        )
                        st.success(f"✅ Prompt '{name}' created with ID `{prompt.id}` (v1)")
                        st.balloons()
                    except Exception as e:
                        st.error(f"Error: {e}")
