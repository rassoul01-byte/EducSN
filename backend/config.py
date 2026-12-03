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
    # One account from one address / one account from anywhere (a distributed guess)
    max_failures_per_identifier: int = Field(5, validation_alias=AliasChoices("EDUCSN_MAX_FAILURES_PER_IDENTIFIER"))
    max_failures_per_account: int = Field(20, validation_alias=AliasChoices("EDUCSN_MAX_FAILURES_PER_ACCOUNT"))
    max_failures_per_ip: int = Field(30, validation_alias=AliasChoices("EDUCSN_MAX_FAILURES_PER_IP"))
    max_registrations_per_ip_hour: int = Field(5, validation_alias=AliasChoices("EDUCSN_MAX_REGISTRATIONS_PER_IP_HOUR"))
    # Read the client IP from X-Forwarded-For (only behind a trusted proxy such as Vercel)
    trust_proxy: Optional[bool] = Field(None, validation_alias=AliasChoices("EDUCSN_TRUST_PROXY"))

    database_url: str = Field("sqlite:///./educsn.db", validation_alias=AliasChoices("DATABASE_URL"))
    allowed_origins_csv: str = Field("http://localhost:3000,http://127.0.0.1:3000",
                                     validation_alias=AliasChoices("ALLOWED_ORIGINS"))

    superadmin_email: str = Field("", validation_alias=AliasChoices("SUPERADMIN_EMAIL"))
    superadmin_password: str = Field("", validation_alias=AliasChoices("SUPERADMIN_PASSWORD"))
    # Base32 secret of the console account's authenticator app (two-step login). Required in
    # production: generate it with `python tools/new_totp_secret.py`.
    superadmin_totp_secret: Optional[str] = Field(None, validation_alias=AliasChoices("SUPERADMIN_TOTP_SECRET"))
    saas_admin_phone: str = Field("782373942", validation_alias=AliasChoices("SAAS_ADMIN_PHONE"))
    # Numbers on which schools pay their EducSN subscription (default: SAAS_ADMIN_PHONE). The
    # director sends the money, gives the transaction ID, and the console confirms it.
    saas_wave_phone: Optional[str] = Field(None, validation_alias=AliasChoices("SAAS_WAVE_PHONE"))
    saas_om_phone: Optional[str] = Field(None, validation_alias=AliasChoices("SAAS_OM_PHONE"))
    tuition_amount: float = Field(90000.0, validation_alias=AliasChoices("EDUCSN_TUITION_AMOUNT"))

    vercel: Optional[str] = Field(None, validation_alias=AliasChoices("VERCEL"))  # set by Vercel ("1")

    # Online payments: "manual" (staff confirms on the merchant account), "paydunya", or
    # "simulator" (development only: a fake checkout page served by the API itself)
    payment_provider: str = Field("manual", validation_alias=AliasChoices("PAYMENT_PROVIDER"))
    paydunya_mode: str = Field("test", validation_alias=AliasChoices("PAYDUNYA_MODE"))  # "test" (sandbox) | "live"
    paydunya_master_key: Optional[str] = Field(None, validation_alias=AliasChoices("PAYDUNYA_MASTER_KEY"))
    paydunya_private_key: Optional[str] = Field(None, validation_alias=AliasChoices("PAYDUNYA_PRIVATE_KEY"))
    paydunya_token: Optional[str] = Field(None, validation_alias=AliasChoices("PAYDUNYA_TOKEN"))
    # Public URLs used in the provider callbacks (no trailing slash)
    public_api_url: str = Field("http://localhost:8000", validation_alias=AliasChoices("PUBLIC_API_URL"))
    public_app_url: str = Field("http://localhost:3000", validation_alias=AliasChoices("PUBLIC_APP_URL"))
    # SMS: "none" (in-app inbox only), "orange" (Orange SMS API Senegal) or "simulator" (development)
    sms_provider: str = Field("none", validation_alias=AliasChoices("SMS_PROVIDER"))
    # "Authorization header" given by the Orange Developer portal ("Basic ..."), or client id + secret
    orange_sms_authorization: Optional[str] = Field(None, validation_alias=AliasChoices("ORANGE_SMS_AUTHORIZATION"))
    orange_sms_client_id: Optional[str] = Field(None, validation_alias=AliasChoices("ORANGE_SMS_CLIENT_ID"))
    orange_sms_client_secret: Optional[str] = Field(None, validation_alias=AliasChoices("ORANGE_SMS_CLIENT_SECRET"))
    orange_sms_sender_number: str = Field("2210000", validation_alias=AliasChoices("ORANGE_SMS_SENDER_NUMBER"))
    orange_sms_sender_name: Optional[str] = Field(None, validation_alias=AliasChoices("ORANGE_SMS_SENDER_NAME"))  # approved by Orange
    sms_batch_size: int = Field(10, validation_alias=AliasChoices("SMS_BATCH_SIZE"))  # SMS sent right after an action

    # Secret sent by Vercel Cron in "Authorization: Bearer <CRON_SECRET>"
    cron_secret: Optional[str] = Field(None, validation_alias=AliasChoices("CRON_SECRET"))

    # Retention periods (see services/personal_data.py), to be validated legally
    notification_retention_days: int = Field(365, validation_alias=AliasChoices("NOTIFICATION_RETENTION_DAYS"))
    audit_retention_days: int = Field(1095, validation_alias=AliasChoices("AUDIT_RETENTION_DAYS"))

    # Isolation between schools in the database (PostgreSQL row-level security, migration 0012).
    # Only for an emergency: turning it off leaves the application's own checks alone.
    row_level_security: bool = Field(True, validation_alias=AliasChoices("EDUCSN_ROW_LEVEL_SECURITY"))

    # Error tracking (see services/observability.py): nothing is sent without a DSN
    sentry_dsn: Optional[str] = Field(None, validation_alias=AliasChoices("SENTRY_DSN"))
    vercel_git_commit_sha: Optional[str] = Field(None, validation_alias=AliasChoices("VERCEL_GIT_COMMIT_SHA"))

    @property
    def behind_proxy(self) -> bool:
        return self.trust_proxy if self.trust_proxy is not None else self.is_serverless

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @property
    def dev_tools_allowed(self) -> bool:
        """Payment and SMS simulators: development machines only, never on Vercel or in production."""
        return not self.is_production and not self.is_serverless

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
