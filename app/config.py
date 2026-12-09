from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    app_name: str = '晨光早报 API'
    secret_key: str = Field(
        'morning-glory-dev-secret-change-in-production',
        validation_alias=AliasChoices('SECRET_KEY', 'secret_key'),
    )
    unsplash_access_key: str = ''
    qweather_key: str = Field('', validation_alias=AliasChoices('QWEATHER_KEY', 'qweather_key'))
    qweather_host: str = Field('', validation_alias=AliasChoices('QWEATHER_HOST', 'qweather_host'))
    api_hz_id: str = Field('', validation_alias=AliasChoices('APIHZ_ID', 'API_HZ_ID', 'api_hz_id'))
    api_hz_key: str = Field('', validation_alias=AliasChoices('APIHZ_KEY', 'API_HZ_KEY', 'api_hz_key'))
    weather_cache_seconds: int = 600
    news_cache_seconds: int = 300
    database_url: str = 'sqlite:///./app.db'
    cors_origins: list[str] = ['http://localhost:3000', 'http://localhost:5173']


settings = Settings()
