"""
Database session management and seed data.
"""
from db.models import init_db, User, Prompt, PromptVersion, PromptStatus, DeploymentStage
from datetime import datetime
import hashlib


def get_session(db_url: str = "sqlite:///promptops.db"):
    """Get a new DB session."""
    _, Session = init_db(db_url)
    return Session()


def seed_demo_data(session):
    """Populate database with demo data for first-run experience."""
    if session.query(User).count() > 0:
        return  # Already seeded

    # Demo user
    demo_user = User(
        id="demo-user-01",
        username="demo",
        email="demo@promptops.dev",
        password_hash=hashlib.sha256("demo123".encode()).hexdigest(),
        role="admin",
    )
    session.add(demo_user)

    # Sample prompts
    prompts_data = [
        {
            "id": "prm-summarizer",
            "name": "Article Summarizer",
            "description": "Summarizes news articles into concise bullet points",
            "prompt_type": "completion",
            "category": "summarization",
            "tags": ["news", "summarization", "production"],
            "use_case": "Newsroom article summarization pipeline",
            "status": PromptStatus.ACTIVE,
            "deployment_stage": DeploymentStage.PRODUCTION,
            "current_version": 3,
            "model_used": "gpt-4o-mini",
        },
        {
            "id": "prm-qa-bot",
            "name": "Customer QA Bot",
            "description": "Answers customer questions based on knowledge base",
            "prompt_type": "chat",
            "category": "question_answering",
            "tags": ["support", "qa", "rag"],
            "use_case": "Customer support chatbot",
            "status": PromptStatus.ACTIVE,
            "deployment_stage": DeploymentStage.STAGING,
            "current_version": 2,
            "model_used": "gpt-4o",
        },
        {
            "id": "prm-code-rev",
            "name": "Code Review Assistant",
            "description": "Reviews code for bugs, style issues, and suggests improvements",
            "prompt_type": "instruction",
            "category": "coding",
            "tags": ["code-review", "engineering", "draft"],
            "use_case": "CI/CD code review automation",
            "status": PromptStatus.DRAFT,
            "deployment_stage": DeploymentStage.DEVELOPMENT,
            "current_version": 1,
            "model_used": "gpt-4o",
        },
    ]

    versions_data = {
        "prm-summarizer": [
            {"v": 1, "template": "Summarize the following article:\n\n{article}\n\nProvide a brief summary.", "system": "You are a helpful assistant.", "temp": 0.5},
            {"v": 2, "template": "Summarize the following article into 3-5 bullet points. Focus on key facts and figures.\n\n{article}", "system": "You are an expert news editor. Be concise and factual.", "temp": 0.3},
            {"v": 3, "template": "You are given a news article. Produce a structured summary with:\n1. Headline (≤10 words)\n2. Key Points (3-5 bullets)\n3. Impact Statement (1 sentence)\n\nArticle:\n{article}", "system": "You are a senior news analyst. Prioritize accuracy over brevity. Never hallucinate facts.", "temp": 0.2, "stable": True},
        ],
        "prm-qa-bot": [
            {"v": 1, "template": "Answer the question based on the context.\n\nContext: {context}\nQuestion: {question}", "system": "You are a helpful customer support agent.", "temp": 0.7},
            {"v": 2, "template": "You are a customer support agent. Answer ONLY based on the provided context. If the answer is not in the context, say 'I don't have that information.'\n\nContext:\n{context}\n\nCustomer Question:\n{question}", "system": "You are a precise, helpful customer support agent. Never make up information.", "temp": 0.3, "stable": True},
        ],
        "prm-code-rev": [
            {"v": 1, "template": "Review this code and provide feedback:\n\n```{language}\n{code}\n```\n\nFocus on: bugs, performance, readability, security.", "system": "You are a senior software engineer performing code review.", "temp": 0.4},
        ],
    }

    for pd in prompts_data:
        prompt = Prompt(owner_id="demo-user-01", **pd)
        session.add(prompt)

        for vd in versions_data.get(pd["id"], []):
            version = PromptVersion(
                prompt_id=pd["id"],
                version_number=vd["v"],
                template=vd["template"],
                system_prompt=vd.get("system", ""),
                temperature=vd.get("temp", 0.7),
                model=pd["model_used"],
                is_stable=vd.get("stable", False),
                change_summary=f"Version {vd['v']} of {pd['name']}",
                created_by="demo-user-01",
            )
            session.add(version)

    session.commit()
