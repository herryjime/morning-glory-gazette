from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    app_name: str = 'Team API'
    unsplash_access_key: str = ''
    api_hz_id: str = Field('', validation_alias=AliasChoices('APIHZ_ID', 'API_HZ_ID', 'api_hz_id'))
    api_hz_key: str = Field('', validation_alias=AliasChoices('APIHZ_KEY', 'API_HZ_KEY', 'api_hz_key'))
    weather_cache_seconds: int = 600
    database_url: str = 'sqlite:///./app.db'
    cors_origins: list[str] = ['http://localhost:3000', 'http://localhost:5173']


settings = Settings()
