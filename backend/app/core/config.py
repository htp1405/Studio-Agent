from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Agent Studio"
    APP_VERSION: str = "0.1.0"

    FRONTEND_ORIGIN: str = "http://localhost:5173"

    DATABASE_URL: str = ""
    GEMINI_API_KEY: str = ""

    STORAGE_DIR: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
