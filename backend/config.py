from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    cors_origins: str = "http://127.0.0.1:8000,http://localhost:8000"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_secret_key: str = ""
    supabase_jwt_secret: str = ""
    trusted_proxy_ips: str = ""
    groq_api_key: str = ""
    platform_admin_user_ids: str = ""
    platform_admin_bootstrap_secret: str = ""
    backend_api_url: str = "http://127.0.0.1:8000"
    frontend_origin: str = ""
    supabase_database_url: str = ""
    payment_provider: str = ""
    payment_provider_secret: str = ""
    notification_provider: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def trusted_proxy_ip_list(self) -> list[str]:
        return [item.strip() for item in self.trusted_proxy_ips.split(",") if item.strip()]

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_anon_key)

    @property
    def supabase_server_configured(self) -> bool:
        return bool(self.supabase_configured and self.supabase_secret_key)

    @property
    def recovery_frontend_origin(self) -> str:
        if self.frontend_origin.strip():
            return self.frontend_origin.strip()
        if self.app_env == "production":
            return "https://nynsa-tech-platform.vercel.app"
        return "http://127.0.0.1:8000"


@lru_cache
def get_settings() -> Settings:
    return Settings()
