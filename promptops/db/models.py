"""
PromptOps Database Models
=========================
Enterprise-grade SQLAlchemy ORM models for the PromptOps platform.
Covers all entities: users, prompts, versions, evaluations, experiments,
hallucination scores, token usage, latency metrics, deployments, and audit logs.
"""

import uuid
import enum
from datetime import datetime
from sqlalchemy import (
    create_engine, Column, String, Integer, Float, Text, DateTime,
    Boolean, Enum, ForeignKey, JSON, Index
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker

Base = declarative_base()


# ─── Enums ────────────────────────────────────────────────────────────────────

class PromptStatus(str, enum.Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"
    DEPRECATED = "deprecated"

class DeploymentStage(str, enum.Enum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"

class ExperimentStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

class RiskLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# ─── Helper ───────────────────────────────────────────────────────────────────

def generate_id():
    return str(uuid.uuid4())[:12]


# ─── Users ────────────────────────────────────────────────────────────────────

class User(Base):
    """User accounts for the PromptOps platform."""
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=generate_id)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default="user")  # user, admin, reviewer
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_login = Column(DateTime)

    prompts = relationship("Prompt", back_populates="owner")
    audit_logs = relationship("AuditLog", back_populates="user")


# ─── Prompts ──────────────────────────────────────────────────────────────────

class Prompt(Base):
    """Central prompt registry – each row is a prompt project."""
    __tablename__ = "prompts"

    id = Column(String, primary_key=True, default=generate_id)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text)
    prompt_type = Column(String(50))  # completion, chat, instruction, etc.
    category = Column(String(100))    # summarization, qa, coding, etc.
    tags = Column(JSON, default=list)
    use_case = Column(Text)
    expected_output = Column(Text)
    evaluation_criteria = Column(Text)
    owner_id = Column(String, ForeignKey("users.id"))
    status = Column(Enum(PromptStatus), default=PromptStatus.DRAFT)
    deployment_stage = Column(Enum(DeploymentStage), default=DeploymentStage.DEVELOPMENT)
    current_version = Column(Integer, default=1)
    model_used = Column(String(100))
    git_commit_hash = Column(String(40))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("User", back_populates="prompts")
    versions = relationship("PromptVersion", back_populates="prompt", order_by="PromptVersion.version_number")
    evaluations = relationship("Evaluation", back_populates="prompt")
    experiments = relationship("Experiment", back_populates="prompt")

    __table_args__ = (
        Index("idx_prompt_category", "category"),
        Index("idx_prompt_status", "status"),
    )


# ─── Prompt Versions ─────────────────────────────────────────────────────────

class PromptVersion(Base):
    """Immutable snapshot of a prompt at a point in time."""
    __tablename__ = "prompt_versions"

    id = Column(String, primary_key=True, default=generate_id)
    prompt_id = Column(String, ForeignKey("prompts.id"), nullable=False)
    version_number = Column(Integer, nullable=False)
    template = Column(Text, nullable=False)
    system_prompt = Column(Text)
    variables = Column(JSON, default=list)       # list of variable names
    temperature = Column(Float, default=0.7)
    max_tokens = Column(Integer, default=1024)
    model = Column(String(100))
    is_stable = Column(Boolean, default=False)
    change_summary = Column(Text)
    git_commit_hash = Column(String(40))
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(String, ForeignKey("users.id"))

    prompt = relationship("Prompt", back_populates="versions")

    __table_args__ = (
        Index("idx_version_prompt", "prompt_id", "version_number", unique=True),
    )


# ─── Evaluations ─────────────────────────────────────────────────────────────

class Evaluation(Base):
    """Single evaluation run against a prompt version."""
    __tablename__ = "evaluations"

    id = Column(String, primary_key=True, default=generate_id)
    prompt_id = Column(String, ForeignKey("prompts.id"), nullable=False)
    version_id = Column(String, ForeignKey("prompt_versions.id"))
    input_text = Column(Text, nullable=False)
    output_text = Column(Text)
    ground_truth = Column(Text)
    model_used = Column(String(100))
    latency_ms = Column(Float)
    input_tokens = Column(Integer)
    output_tokens = Column(Integer)
    total_tokens = Column(Integer)
    estimated_cost = Column(Float)
    relevance_score = Column(Float)
    faithfulness_score = Column(Float)
    hallucination_score = Column(Float)
    toxicity_score = Column(Float)
    similarity_score = Column(Float)
    consistency_score = Column(Float)
    human_rating = Column(Integer)  # 1-5
    judge_rating = Column(Float)    # LLM-as-judge
    metadata = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)

    prompt = relationship("Prompt", back_populates="evaluations")


# ─── Experiments (A/B Tests) ──────────────────────────────────────────────────

class Experiment(Base):
    """A/B test comparing two prompt versions."""
    __tablename__ = "experiments"

    id = Column(String, primary_key=True, default=generate_id)
    name = Column(String(255), nullable=False)
    prompt_id = Column(String, ForeignKey("prompts.id"))
    version_a_id = Column(String, ForeignKey("prompt_versions.id"))
    version_b_id = Column(String, ForeignKey("prompt_versions.id"))
    input_text = Column(Text, nullable=False)
    output_a = Column(Text)
    output_b = Column(Text)
    latency_a_ms = Column(Float)
    latency_b_ms = Column(Float)
    tokens_a = Column(Integer)
    tokens_b = Column(Integer)
    cost_a = Column(Float)
    cost_b = Column(Float)
    relevance_a = Column(Float)
    relevance_b = Column(Float)
    hallucination_a = Column(Float)
    hallucination_b = Column(Float)
    similarity_score = Column(Float)
    winner = Column(String(1))  # "A" or "B" or "TIE"
    user_rating_a = Column(Integer)
    user_rating_b = Column(Integer)
    status = Column(Enum(ExperimentStatus), default=ExperimentStatus.PENDING)
    created_at = Column(DateTime, default=datetime.utcnow)

    prompt = relationship("Prompt", back_populates="experiments")


# ─── Hallucination Scores ────────────────────────────────────────────────────

class HallucinationScore(Base):
    """Detailed hallucination analysis for an evaluation."""
    __tablename__ = "hallucination_scores"

    id = Column(String, primary_key=True, default=generate_id)
    evaluation_id = Column(String, ForeignKey("evaluations.id"))
    reference_text = Column(Text)
    generated_text = Column(Text)
    embedding_similarity = Column(Float)
    contradiction_score = Column(Float)
    unsupported_claims = Column(JSON, default=list)
    hallucination_score = Column(Float)
    confidence = Column(Float)
    risk_level = Column(Enum(RiskLevel), default=RiskLevel.LOW)
    created_at = Column(DateTime, default=datetime.utcnow)


# ─── Token Usage ──────────────────────────────────────────────────────────────

class TokenUsage(Base):
    """Granular token consumption tracking."""
    __tablename__ = "token_usage"

    id = Column(String, primary_key=True, default=generate_id)
    prompt_id = Column(String, ForeignKey("prompts.id"))
    version_id = Column(String, ForeignKey("prompt_versions.id"))
    user_id = Column(String, ForeignKey("users.id"))
    model = Column(String(100))
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    estimated_cost = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("idx_token_usage_date", "created_at"),
    )


# ─── Latency Metrics ─────────────────────────────────────────────────────────

class LatencyMetric(Base):
    """Per-request latency measurement."""
    __tablename__ = "latency_metrics"

    id = Column(String, primary_key=True, default=generate_id)
    prompt_id = Column(String, ForeignKey("prompts.id"))
    version_id = Column(String, ForeignKey("prompt_versions.id"))
    model = Column(String(100))
    response_time_ms = Column(Float)
    model_latency_ms = Column(Float)
    total_latency_ms = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("idx_latency_date", "created_at"),
    )


# ─── Deployments ──────────────────────────────────────────────────────────────

class Deployment(Base):
    """Tracks prompt promotion across dev → staging → prod."""
    __tablename__ = "deployments"

    id = Column(String, primary_key=True, default=generate_id)
    prompt_id = Column(String, ForeignKey("prompts.id"))
    version_id = Column(String, ForeignKey("prompt_versions.id"))
    stage = Column(Enum(DeploymentStage), nullable=False)
    deployed_by = Column(String, ForeignKey("users.id"))
    approved_by = Column(String, ForeignKey("users.id"), nullable=True)
    is_active = Column(Boolean, default=True)
    rollback_from = Column(String, ForeignKey("deployments.id"), nullable=True)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


# ─── Audit Log ────────────────────────────────────────────────────────────────

class AuditLog(Base):
    """Immutable audit trail for governance & compliance."""
    __tablename__ = "audit_logs"

    id = Column(String, primary_key=True, default=generate_id)
    user_id = Column(String, ForeignKey("users.id"))
    action = Column(String(100), nullable=False)   # create_prompt, deploy, rollback, etc.
    entity_type = Column(String(50))               # prompt, version, deployment
    entity_id = Column(String)
    details = Column(JSON, default=dict)
    ip_address = Column(String(45))
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="audit_logs")

    __table_args__ = (
        Index("idx_audit_action", "action"),
        Index("idx_audit_date", "created_at"),
    )


# ─── GitHub Commits ──────────────────────────────────────────────────────────

class GitHubCommit(Base):
    """Tracks prompt snapshots committed to Git."""
    __tablename__ = "github_commits"

    id = Column(String, primary_key=True, default=generate_id)
    prompt_id = Column(String, ForeignKey("prompts.id"))
    version_id = Column(String, ForeignKey("prompt_versions.id"))
    commit_hash = Column(String(40))
    commit_message = Column(Text)
    file_path = Column(String(500))
    diff_summary = Column(Text)
    committed_by = Column(String, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)


# ─── Database Init ────────────────────────────────────────────────────────────

def init_db(db_url: str = "sqlite:///promptops.db"):
    """Create engine, tables, and return session factory."""
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    return engine, Session
