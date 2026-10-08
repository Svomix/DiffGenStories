from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    DB_HOST: str
    DB_PORT: int
    DB_USER: str
    DB_PASSWORD: str
    DB_NAME: str
    @property
    def DATABASE_URL_asyncpg(self):
        return URL.create(drivername='postgresql+asyncpg', username=self.DB_USER,
                          password=self.DB_PASSWORD, database=self.DB_NAME, port=self.DB_PORT, host=self.DB_HOST)

    model_config = SettingsConfigDict(env_file=".env")

settings = Settings()