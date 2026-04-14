from __future__ import annotations

from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    host: str = Field(default='127.0.0.1', alias='HOST')
    port: int = Field(default=8000, alias='PORT')
    log_level: str = Field(default='INFO', alias='LOG_LEVEL')
    allowed_hosts_csv: str = Field(default='localhost,127.0.0.1,localhost:*,127.0.0.1:*', alias='ALLOWED_HOSTS')
    allowed_origins_csv: str = Field(default='', alias='ALLOWED_ORIGINS')

    cache_ttl_seconds: int = Field(default=21600, alias='CACHE_TTL_SECONDS')
    http_timeout_seconds: int = Field(default=45, alias='HTTP_TIMEOUT_SECONDS')

    biomcp_mode: str = Field(default='cli', alias='BIOMCP_MODE')
    biomcp_http_url: str = Field(default='http://127.0.0.1:8080', alias='BIOMCP_HTTP_URL')

    user_agent: str = Field(default='clinical-trial-intelligence-mcp/1.0 (public-data-only)', alias='USER_AGENT')

    default_trial_limit: int = Field(default=50, alias='DEFAULT_TRIAL_LIMIT')
    max_trial_limit: int = Field(default=100, alias='MAX_TRIAL_LIMIT')

    pubmed_email: str = Field(default='your-email@example.com', alias='PUBMED_EMAIL')
    pubmed_tool: str = Field(default='clinical_trial_intelligence_mcp', alias='PUBMED_TOOL')

    enable_counterfactuals: bool = Field(default=True, alias='ENABLE_COUNTERFACTUALS')

    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')

    @property
    def allowed_hosts(self) -> list[str]:
        return [item.strip() for item in self.allowed_hosts_csv.split(',') if item.strip()]

    @property
    def allowed_origins(self) -> list[str]:
        return [item.strip() for item in self.allowed_origins_csv.split(',') if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
