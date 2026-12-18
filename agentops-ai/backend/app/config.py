import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///agentops.db"
    redis_url: str = ""
    openai_api_key: str = ""
    model: str = "gpt-4.1-mini"
    judge_model: str = "gpt-4.1-mini"
    demo_mode: bool = True
    origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"
    max_concurrent_runs: int = 4
    tool_timeout: float = 15.0

    @classmethod
    def from_env(cls):
        return cls(
            database_url=os.getenv("DATABASE_URL", cls.database_url),
            redis_url=os.getenv("REDIS_URL", ""),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            model=os.getenv("OPENAI_MODEL", cls.model),
            judge_model=os.getenv("OPENAI_JUDGE_MODEL", os.getenv("OPENAI_MODEL", cls.model)),
            demo_mode=os.getenv("DEMO_MODE", "true").lower() in {"1","true","yes"},
            origins=os.getenv("CORS_ORIGINS", cls.origins),
            max_concurrent_runs=max(1, int(os.getenv("MAX_CONCURRENT_RUNS", "4"))),
            tool_timeout=float(os.getenv("TOOL_TIMEOUT", "15")),
        )
