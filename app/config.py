from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    app_name: str = 'Team API'
    database_url: str = 'sqlite:///./app.db'
    cors_origins: list[str] = ['http://localhost:3000', 'http://localhost:5173']


settings = Settings()
