"""
GitHub Integration Service
===========================
Manages prompt snapshots as JSON/YAML files tracked in a local
git-like history. When a GitHub token and repo are configured,
it can push commits to a remote repository.

Educational note: This module teaches students how prompts can
be treated as version-controlled artifacts — just like code.
"""

import json
import os
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

from db.models import GitHubCommit, Prompt, PromptVersion

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path("prompts_repo")


class GitHubIntegrationService:
    """
    Manages local prompt snapshots and optional GitHub sync.

    Design decision: We keep a local file-based history even without
    GitHub configured, so students can see how prompt artifacts would
    be stored in version control.
    """

    def __init__(self, session, github_token: Optional[str] = None,
                 github_repo: Optional[str] = None):
        self.session = session
        self.github_token = github_token
        self.github_repo = github_repo
        self._ensure_dirs()

    def _ensure_dirs(self):
        PROMPTS_DIR.mkdir(exist_ok=True)
        (PROMPTS_DIR / "snapshots").mkdir(exist_ok=True)

    def snapshot_prompt(self, prompt: Prompt, version: PromptVersion,
                        author: str = "system") -> Dict[str, Any]:
        """
        Create a JSON snapshot of a prompt version and record it
        as a commit in the database.

        Returns dict with commit_hash, file_path, and metadata.
        """
        # Build prompt artifact
        artifact = {
            "prompt_id": prompt.id,
            "name": prompt.name,
            "type": prompt.prompt_type or "",
            "category": prompt.category or "",
            "version": version.version_number,
            "model": version.model_used or prompt.model_used or "",
            "temperature": version.temperature,
            "system_prompt": version.system_prompt or "",
            "template": version.template_text or "",
            "variables": version.variables_json or "[]",
            "change_summary": version.change_summary or "",
            "is_stable": version.is_stable,
            "deployment_stage": prompt.deployment_stage.value if prompt.deployment_stage else "development",
            "tags": prompt.tags or "",
            "metadata": {
                "created_at": version.created_at.isoformat() if version.created_at else "",
                "prompt_created_at": prompt.created_at.isoformat() if prompt.created_at else "",
                "owner": prompt.owner or author,
            },
            "snapshot_timestamp": datetime.utcnow().isoformat(),
        }

        # Generate commit hash
        content_str = json.dumps(artifact, sort_keys=True)
        commit_hash = hashlib.sha256(content_str.encode()).hexdigest()[:12]

        # Write file
        safe_name = prompt.name.lower().replace(" ", "_").replace("/", "_")
        filename = f"{safe_name}_v{version.version_number}.json"
        filepath = PROMPTS_DIR / "snapshots" / filename

        with open(filepath, "w") as f:
            json.dump(artifact, f, indent=2)

        # Also write a latest pointer
        latest_path = PROMPTS_DIR / f"{safe_name}_latest.json"
        with open(latest_path, "w") as f:
            json.dump(artifact, f, indent=2)

        # Record in database
        commit = GitHubCommit(
            prompt_id=prompt.id,
            version_id=version.id,
            commit_hash=commit_hash,
            commit_message=f"Update {prompt.name} to v{version.version_number}: {version.change_summary or 'no summary'}",
            file_path=str(filepath),
            author=author,
            branch="main",
        )
        self.session.add(commit)
        self.session.commit()

        logger.info(f"Snapshot created: {commit_hash} for {prompt.name} v{version.version_number}")

        return {
            "commit_hash": commit_hash,
            "file_path": str(filepath),
            "artifact": artifact,
        }

    def get_commit_history(self, prompt_id: Optional[int] = None,
                           limit: int = 50) -> List[GitHubCommit]:
        """Retrieve commit history, optionally filtered by prompt."""
        query = self.session.query(GitHubCommit).order_by(GitHubCommit.committed_at.desc())
        if prompt_id:
            query = query.filter_by(prompt_id=prompt_id)
        return query.limit(limit).all()

    def get_snapshot(self, commit_hash: str) -> Optional[Dict]:
        """Load a snapshot by its commit hash."""
        commit = self.session.query(GitHubCommit).filter_by(commit_hash=commit_hash).first()
        if not commit or not commit.file_path:
            return None
        path = Path(commit.file_path)
        if path.exists():
            with open(path) as f:
                return json.load(f)
        return None

    def diff_commits(self, hash_a: str, hash_b: str) -> Dict[str, Any]:
        """Compare two snapshots and return differences."""
        snap_a = self.get_snapshot(hash_a)
        snap_b = self.get_snapshot(hash_b)
        if not snap_a or not snap_b:
            return {"error": "One or both snapshots not found"}

        changes = {}
        all_keys = set(list(snap_a.keys()) + list(snap_b.keys()))
        for key in all_keys:
            if key == "metadata" or key == "snapshot_timestamp":
                continue
            val_a = snap_a.get(key)
            val_b = snap_b.get(key)
            if val_a != val_b:
                changes[key] = {"old": val_a, "new": val_b}

        return {
            "commit_a": hash_a,
            "commit_b": hash_b,
            "changes": changes,
            "total_changes": len(changes),
        }

    def list_snapshots(self) -> List[str]:
        """List all snapshot files."""
        snap_dir = PROMPTS_DIR / "snapshots"
        if snap_dir.exists():
            return sorted([f.name for f in snap_dir.glob("*.json")])
        return []

    def export_prompt_artifact(self, prompt: Prompt, version: PromptVersion) -> str:
        """Export a prompt as a deployable YAML-like artifact string."""
        artifact = {
            "apiVersion": "promptops/v1",
            "kind": "PromptArtifact",
            "metadata": {
                "name": prompt.name,
                "version": f"v{version.version_number}",
                "stage": prompt.deployment_stage.value if prompt.deployment_stage else "development",
                "model": version.model_used or prompt.model_used or "gpt-4o-mini",
            },
            "spec": {
                "template": version.template_text,
                "system_prompt": version.system_prompt or "",
                "temperature": version.temperature,
                "variables": json.loads(version.variables_json) if version.variables_json else [],
            },
        }
        return json.dumps(artifact, indent=2)
