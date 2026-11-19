from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    DB_HOST: str
    DB_PORT: int
    DB_USER: str
    DB_PASSWORD: str
    DB_NAME: str

    SECRET_KEY: str = "QASDASDabsduhbasuhdbuhbd1b2397deb2379ybd7basudb971gb7basbd791bd7tb27b7bqas97db71b7db78asbd7b1"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    NLP_GRPC_HOST: str = "localhost"
    NLP_GRPC_PORT: int = 50051

    CV_GRPC_HOST: str = "localhost"
    CV_GRPC_PORT: int = 50052

    @property
    def DATABASE_URL_asyncpg(self):
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            database=self.DB_NAME,
            port=self.DB_PORT,
            host=self.DB_HOST,
        )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
