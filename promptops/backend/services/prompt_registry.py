"""
Prompt Registry Service
=======================
Manages the lifecycle of prompts: create, read, update, version, tag,
promote, rollback. Acts as the central source of truth for all prompts.

Educational Note:
-----------------
Think of the Prompt Registry like a container registry (Docker Hub)
but for prompts. Every prompt is a first-class artifact with metadata,
versions, and deployment stages — not just a string in your code.
"""

import logging
from datetime import datetime
from typing import Optional

from db.models import (
    Prompt, PromptVersion, Deployment, AuditLog,
    PromptStatus, DeploymentStage, init_db, generate_id
)

logger = logging.getLogger(__name__)


class PromptRegistry:
    """CRUD operations and lifecycle management for prompts."""

    def __init__(self, session):
        self.session = session

    # ── Create ─────────────────────────────────────────────────────────────

    def create_prompt(
        self,
        name: str,
        template: str,
        owner_id: str = "demo-user-01",
        description: str = "",
        prompt_type: str = "completion",
        category: str = "general",
        tags: list = None,
        system_prompt: str = "",
        model: str = "gpt-4o-mini",
        temperature: float = 0.7,
        use_case: str = "",
        expected_output: str = "",
        evaluation_criteria: str = "",
    ) -> Prompt:
        """Create a new prompt with its first version."""
        prompt = Prompt(
            id=generate_id(),
            name=name,
            description=description,
            prompt_type=prompt_type,
            category=category,
            tags=tags or [],
            use_case=use_case,
            expected_output=expected_output,
            evaluation_criteria=evaluation_criteria,
            owner_id=owner_id,
            status=PromptStatus.DRAFT,
            deployment_stage=DeploymentStage.DEVELOPMENT,
            current_version=1,
            model_used=model,
        )
        self.session.add(prompt)

        version = PromptVersion(
            id=generate_id(),
            prompt_id=prompt.id,
            version_number=1,
            template=template,
            system_prompt=system_prompt,
            temperature=temperature,
            model=model,
            change_summary="Initial version",
            created_by=owner_id,
        )
        self.session.add(version)

        self._audit(owner_id, "create_prompt", "prompt", prompt.id, {"name": name})
        self.session.commit()
        return prompt

    # ── Read ───────────────────────────────────────────────────────────────

    def list_prompts(self, status: Optional[str] = None, category: Optional[str] = None):
        q = self.session.query(Prompt)
        if status:
            q = q.filter(Prompt.status == status)
        if category:
            q = q.filter(Prompt.category == category)
        return q.order_by(Prompt.updated_at.desc()).all()

    def get_prompt(self, prompt_id: str) -> Optional[Prompt]:
        return self.session.query(Prompt).filter_by(id=prompt_id).first()

    def get_versions(self, prompt_id: str):
        return (self.session.query(PromptVersion)
                .filter_by(prompt_id=prompt_id)
                .order_by(PromptVersion.version_number.desc())
                .all())

    def get_version(self, version_id: str) -> Optional[PromptVersion]:
        return self.session.query(PromptVersion).filter_by(id=version_id).first()

    def get_latest_version(self, prompt_id: str) -> Optional[PromptVersion]:
        return (self.session.query(PromptVersion)
                .filter_by(prompt_id=prompt_id)
                .order_by(PromptVersion.version_number.desc())
                .first())

    # ── Version ────────────────────────────────────────────────────────────

    def create_version(
        self,
        prompt_id: str,
        template: str,
        system_prompt: str = "",
        temperature: float = 0.7,
        model: str = "",
        change_summary: str = "",
        user_id: str = "demo-user-01",
    ) -> PromptVersion:
        """Create a new version of an existing prompt."""
        prompt = self.get_prompt(prompt_id)
        if not prompt:
            raise ValueError(f"Prompt {prompt_id} not found")

        new_version_num = prompt.current_version + 1
        prompt.current_version = new_version_num
        prompt.updated_at = datetime.utcnow()
        if model:
            prompt.model_used = model

        version = PromptVersion(
            id=generate_id(),
            prompt_id=prompt_id,
            version_number=new_version_num,
            template=template,
            system_prompt=system_prompt,
            temperature=temperature,
            model=model or prompt.model_used,
            change_summary=change_summary or f"Version {new_version_num}",
            created_by=user_id,
        )
        self.session.add(version)

        self._audit(user_id, "create_version", "prompt_version", version.id,
                     {"prompt_id": prompt_id, "version": new_version_num})
        self.session.commit()
        return version

    # ── Promote / Deploy ───────────────────────────────────────────────────

    def promote(
        self,
        prompt_id: str,
        version_id: str,
        target_stage: DeploymentStage,
        user_id: str = "demo-user-01",
        notes: str = "",
    ) -> Deployment:
        """Promote a prompt version to a deployment stage."""
        prompt = self.get_prompt(prompt_id)
        prompt.deployment_stage = target_stage
        if target_stage == DeploymentStage.PRODUCTION:
            prompt.status = PromptStatus.ACTIVE

        deployment = Deployment(
            id=generate_id(),
            prompt_id=prompt_id,
            version_id=version_id,
            stage=target_stage,
            deployed_by=user_id,
            notes=notes,
        )
        self.session.add(deployment)
        self._audit(user_id, "promote", "deployment", deployment.id,
                     {"stage": target_stage.value})
        self.session.commit()
        return deployment

    # ── Mark Stable ────────────────────────────────────────────────────────

    def mark_stable(self, version_id: str, user_id: str = "demo-user-01"):
        version = self.get_version(version_id)
        if version:
            # Unmark all other versions for this prompt
            for v in self.get_versions(version.prompt_id):
                v.is_stable = False
            version.is_stable = True
            self._audit(user_id, "mark_stable", "prompt_version", version_id)
            self.session.commit()

    # ── Update Status ──────────────────────────────────────────────────────

    def update_status(self, prompt_id: str, status: PromptStatus, user_id: str = "demo-user-01"):
        prompt = self.get_prompt(prompt_id)
        if prompt:
            prompt.status = status
            prompt.updated_at = datetime.utcnow()
            self._audit(user_id, "update_status", "prompt", prompt_id, {"status": status.value})
            self.session.commit()

    # ── Clone ──────────────────────────────────────────────────────────────

    def clone_prompt(self, prompt_id: str, new_name: str, user_id: str = "demo-user-01") -> Prompt:
        """Clone a prompt with all its latest version settings."""
        original = self.get_prompt(prompt_id)
        latest = self.get_latest_version(prompt_id)
        if not original or not latest:
            raise ValueError("Prompt not found")

        return self.create_prompt(
            name=new_name,
            template=latest.template,
            owner_id=user_id,
            description=f"Cloned from {original.name}",
            prompt_type=original.prompt_type,
            category=original.category,
            tags=original.tags,
            system_prompt=latest.system_prompt,
            model=latest.model,
            temperature=latest.temperature,
        )

    # ── Audit ──────────────────────────────────────────────────────────────

    def _audit(self, user_id: str, action: str, entity_type: str, entity_id: str, details: dict = None):
        log = AuditLog(
            id=generate_id(),
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details or {},
        )
        self.session.add(log)
