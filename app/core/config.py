import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # App Settings
    PROJECT_NAME: str = "LOOMRESUME API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # Security / Auth Settings
    AUTH_ENABLED: bool = False
    JWT_SECRET_KEY: str = "loom-resume-dev-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    API_KEY: str | None = None

    # Database Settings
    DATABASE_URL: str | None = os.getenv("DATABASE_URL")
    POSTGRES_USER: str = os.getenv("POSTGRES_USER", "postgres")
    POSTGRES_PASSWORD: str = os.getenv("POSTGRES_PASSWORD", "password")
    POSTGRES_DB: str = os.getenv("POSTGRES_DB", "loom_resume")
    POSTGRES_HOST: str = os.getenv("POSTGRES_HOST", "localhost")
    POSTGRES_PORT: str = os.getenv("POSTGRES_PORT", "5432")

    @property
    def SQLALCHEMY_DATABASE_URL(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # AI Settings
    LANGCHAIN_TRACING_V2: bool = False
    LANGCHAIN_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    GEMINI_API_KEY: str | None = None
    DEEPSEEK_API_KEY: str | None = None
    OPENROUTER_API_KEY: str | None = None
    LLM_API_KEY: str | None = None
    LLM_API_BASE: str | None = None
    LLM_DEFAULT_PROVIDER: str = "ollama"
    LLM_DEFAULT_MODEL: str = "ollama/llama3.1:8b"
    OLLAMA_API_BASE: str = "http://localhost:11434"

    # Embedding Settings
    EMBEDDING_PROVIDER: str = "local"  # "local", "ollama", "openai", "auto"
    LOCAL_EMBEDDING_MODEL: str = "BAAI/bge-base-en-v1.5"
    LOCAL_EMBEDDING_CACHE_DIR: str | None = None
    OLLAMA_EMBEDDING_MODEL: str = "nomic-embed-text"
    EMBEDDING_DIMENSIONS: int = (
        768  # 768 for BAAI/bge-base-en-v1.5 & nomic-embed-text, 1536 for OpenAI
    )

    model_config = SettingsConfigDict(
        env_file=".env", case_sensitive=True, extra="ignore"
    )


settings = Settings()
