import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite+aiosqlite:////home/admin/workspace/data_review_ui/backend/data/dev.db"
    REDIS_URL: str = "redis://localhost:6379/0"
    NAS_DATA_PATH: str = "/home/admin/workspace/egomanip/data/recordings"
    AUDIT_OUTPUT_DIR: str = "/home/admin/workspace/egomanip/data/recordings"
    PROJECT_NAME: str = "Data Review UI"

    class Config:
        env_file = ".env"


settings = Settings()
