"""
Application configuration, read once from environment variables (and from
backend/.env in development). Every setting the application uses lives here.
Environment variables always take precedence over the .env file.
"""
import os
from typing import List, Optional

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))



class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=os.path.join(BACKEND_DIR, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = Field("development", validation_alias=AliasChoices("EDUCSN_ENV"))
    secret_key: Optional[str] = Field(None, validation_alias=AliasChoices("EDUCSN_SECRET_KEY"))
    # Sessions: short access token + longer refresh token (renewed automatically)
    access_token_minutes: int = Field(60, validation_alias=AliasChoices("EDUCSN_ACCESS_TOKEN_MINUTES"))
    refresh_token_days: int = Field(14, validation_alias=AliasChoices("EDUCSN_REFRESH_TOKEN_DAYS"))

    # Brute-force protection (failed attempts within the window)
    rate_limit_window_minutes: int = Field(15, validation_alias=AliasChoices("EDUCSN_RATE_LIMIT_WINDOW_MINUTES"))
    max_failures_per_identifier: int = Field(5, validation_alias=AliasChoices("EDUCSN_MAX_FAILURES_PER_IDENTIFIER"))
    max_failures_per_ip: int = Field(30, validation_alias=AliasChoices("EDUCSN_MAX_FAILURES_PER_IP"))
    max_registrations_per_ip_hour: int = Field(5, validation_alias=AliasChoices("EDUCSN_MAX_REGISTRATIONS_PER_IP_HOUR"))
    # Read the client IP from X-Forwarded-For (only behind a trusted proxy such as Vercel)
    trust_proxy: Optional[bool] = Field(None, validation_alias=AliasChoices("EDUCSN_TRUST_PROXY"))

    database_url: str = Field("sqlite:///./educsn.db", validation_alias=AliasChoices("DATABASE_URL"))
    allowed_origins_csv: str = Field("http://localhost:3000,http://127.0.0.1:3000",
                                     validation_alias=AliasChoices("ALLOWED_ORIGINS"))

    superadmin_email: str = Field("", validation_alias=AliasChoices("SUPERADMIN_EMAIL"))
    superadmin_password: str = Field("", validation_alias=AliasChoices("SUPERADMIN_PASSWORD"))
    saas_admin_phone: str = Field("782373942", validation_alias=AliasChoices("SAAS_ADMIN_PHONE"))
    tuition_amount: float = Field(90000.0, validation_alias=AliasChoices("EDUCSN_TUITION_AMOUNT"))

    vercel: Optional[str] = Field(None, validation_alias=AliasChoices("VERCEL"))  # set by Vercel ("1")

    @property
    def behind_proxy(self) -> bool:
        return self.trust_proxy if self.trust_proxy is not None else self.is_serverless

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @property
    def is_serverless(self) -> bool:
        return bool(self.vercel)

    @property
    def allowed_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins_csv.split(",") if o.strip()]

    @property
    def sqlalchemy_url(self) -> str:
        # Supabase / Heroku style URLs use the deprecated "postgres://" scheme.
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        return url


settings = Settings()
