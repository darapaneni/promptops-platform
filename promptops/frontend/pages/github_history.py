"""
GitHub History Page
===================
View commit history, browse prompt snapshots, and compare
versions as they would appear in a Git repository.
"""

import streamlit as st
import json
from db import get_session
from db.models import Prompt, PromptVersion, GitHubCommit
from backend.services.github_service import GitHubIntegrationService
from configs.settings import get_settings


def render():
    st.header("🐙 GitHub Prompt History")
    st.caption("Version-controlled prompt artifacts with commit tracking")

    session = get_session()
    settings = get_settings()
    github_svc = GitHubIntegrationService(
        session,
        github_token=settings.github_token,
        github_repo=settings.github_repo,
    )

    tab_commits, tab_snapshot, tab_export = st.tabs([
        "📜 Commit Log", "📸 Snapshot Browser", "📦 Export Artifacts"
    ])

    # ── Commit Log ──
    with tab_commits:
        prompts = session.query(Prompt).order_by(Prompt.name).all()

        col_filter, col_action = st.columns([2, 1])
        with col_filter:
            filter_prompt = st.selectbox("Filter by Prompt",
                                          ["All"] + [p.name for p in prompts], key="gh_filter")
        with col_action:
            st.markdown("")
            st.markdown("")
            if st.button("📸 Snapshot All Prompts"):
                count = 0
                for p in prompts:
                    versions = session.query(PromptVersion).filter_by(prompt_id=p.id).all()
                    for v in versions:
                        existing = session.query(GitHubCommit).filter_by(
                            prompt_id=p.id, version_id=v.id).first()
                        if not existing:
                            github_svc.snapshot_prompt(p, v)
                            count += 1
                st.success(f"Created {count} new snapshots.")
                st.rerun()

        prompt_id_filter = None
        if filter_prompt != "All":
            fp = session.query(Prompt).filter_by(name=filter_prompt).first()
            prompt_id_filter = fp.id if fp else None

        commits = github_svc.get_commit_history(prompt_id=prompt_id_filter)

        if not commits:
            st.info("No commits yet. Click 'Snapshot All Prompts' to create initial snapshots, or save/create prompts to generate commits.")
        else:
            for commit in commits:
                p = session.query(Prompt).filter_by(id=commit.prompt_id).first()
                prompt_name = p.name if p else "Unknown"
                date_str = commit.committed_at.strftime("%Y-%m-%d %H:%M") if commit.committed_at else ""

                with st.expander(f"`{commit.commit_hash}` — {prompt_name} — {date_str}"):
                    st.markdown(f"**Message:** {commit.commit_message}")
                    st.markdown(f"**Branch:** `{commit.branch or 'main'}`")
                    st.markdown(f"**Author:** {commit.author or 'system'}")
                    st.markdown(f"**File:** `{commit.file_path or '—'}`")

                    # Load and show snapshot
                    snapshot = github_svc.get_snapshot(commit.commit_hash)
                    if snapshot:
                        st.json(snapshot)

    # ── Snapshot Browser ──
    with tab_snapshot:
        snapshots = github_svc.list_snapshots()

        if not snapshots:
            st.info("No snapshots found. Generate snapshots from the Commit Log tab.")
        else:
            st.markdown(f"**{len(snapshots)} snapshot(s)** in repository")

            selected_snap = st.selectbox("Select Snapshot", snapshots, key="snap_sel")

            if selected_snap:
                from pathlib import Path
                snap_path = Path("prompts_repo") / "snapshots" / selected_snap
                if snap_path.exists():
                    with open(snap_path) as f:
                        data = json.load(f)

                    col1, col2, col3 = st.columns(3)
                    col1.metric("Version", f"v{data.get('version', '?')}")
                    col2.metric("Model", data.get("model", "—"))
                    col3.metric("Stage", data.get("deployment_stage", "—"))

                    st.markdown("**Template:**")
                    st.code(data.get("template", ""), language="markdown")

                    if data.get("system_prompt"):
                        st.markdown("**System Prompt:**")
                        st.code(data["system_prompt"], language="markdown")

                    st.markdown("**Full Artifact JSON:**")
                    st.json(data)

        # Diff tool
        st.markdown("---")
        st.subheader("🔍 Compare Commits")

        all_commits = session.query(GitHubCommit).order_by(GitHubCommit.committed_at.desc()).all()
        if len(all_commits) >= 2:
            commit_labels = [f"{c.commit_hash} — {c.commit_message[:50]}" for c in all_commits]
            col1, col2 = st.columns(2)
            with col1:
                idx_a = st.selectbox("Commit A", range(len(all_commits)),
                                      format_func=lambda i: commit_labels[i], key="diff_a")
            with col2:
                idx_b = st.selectbox("Commit B", range(len(all_commits)),
                                      format_func=lambda i: commit_labels[i],
                                      index=min(1, len(all_commits) - 1), key="diff_b")

            if st.button("Compare Commits"):
                diff_result = github_svc.diff_commits(
                    all_commits[idx_a].commit_hash,
                    all_commits[idx_b].commit_hash,
                )
                if "error" in diff_result:
                    st.error(diff_result["error"])
                elif diff_result["total_changes"] == 0:
                    st.success("No differences found.")
                else:
                    st.markdown(f"**{diff_result['total_changes']} field(s) changed**")
                    for field, change in diff_result["changes"].items():
                        with st.expander(f"📝 {field}"):
                            c1, c2 = st.columns(2)
                            with c1:
                                st.markdown("**Old:**")
                                if isinstance(change["old"], str) and len(change["old"]) > 100:
                                    st.code(change["old"], language="markdown")
                                else:
                                    st.write(change["old"])
                            with c2:
                                st.markdown("**New:**")
                                if isinstance(change["new"], str) and len(change["new"]) > 100:
                                    st.code(change["new"], language="markdown")
                                else:
                                    st.write(change["new"])

    # ── Export Artifacts ──
    with tab_export:
        st.subheader("Export Prompt as Deployment Artifact")
        st.caption("Generate Kubernetes-style prompt manifests for deployment pipelines")

        prompts = session.query(Prompt).order_by(Prompt.name).all()
        if prompts:
            sel = st.selectbox("Select Prompt", [p.name for p in prompts], key="export_sel")
            prompt = next(p for p in prompts if p.name == sel)
            versions = session.query(PromptVersion).filter_by(prompt_id=prompt.id).order_by(
                PromptVersion.version_number.desc()).all()
            if versions:
                ver_sel = st.selectbox("Version",
                                        [f"v{v.version_number}" for v in versions], key="export_ver")
                version = versions[[f"v{v.version_number}" for v in versions].index(ver_sel)]

                artifact_str = github_svc.export_prompt_artifact(prompt, version)

                st.code(artifact_str, language="json")

                st.download_button(
                    "⬇️ Download Artifact",
                    data=artifact_str,
                    file_name=f"{prompt.name.lower().replace(' ', '_')}_v{version.version_number}_artifact.json",
                    mime="application/json",
                )

    session.close()
