from contextlib import asynccontextmanager
from copy import deepcopy
from pathlib import Path
import hashlib
import hmac
import ipaddress
import logging
import re
import httpx
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from backend.config import get_settings
from backend.domain import ApplicationStatus, Permission
from backend.errors import PlatformError, platform_error_handler
from backend.services import AuthorisationService
from backend.store import InMemoryStore
from backend.auth import AuthenticationError, InMemoryDevelopmentAuth, SupabaseAuthAdapter
from backend.repositories import (
    RecordNotFound,
    RepositoryError,
    SupabasePlatformRepository,
    SupabaseRetailOSRepository,
)


ROOT = Path(__file__).resolve().parent.parent
logger = logging.getLogger(__name__)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    display_name: str = Field(min_length=1, max_length=100)


class ApplicationRequest(BaseModel):
    business_name: str = Field(min_length=2, max_length=160)
    legal_name: str | None = Field(default=None, max_length=160)
    tax_identifier: str | None = Field(default=None, max_length=64)


class SubscriptionTransitionRequest(BaseModel):
    business_id: str
    target_state: str


class SupportAccessRequest(BaseModel):
    business_id: str
    reason: str = Field(min_length=10, max_length=500)
    requested_scope: str = Field(min_length=3, max_length=500)
    expires_at: str


class EmailPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class RecoveryRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class UsernameLoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    business_uid: str | None = Field(default=None, pattern=r"^[0-9]{10}$")
    position: str | None = Field(default=None, min_length=2, max_length=100)
    mfa_code: str | None = Field(default=None, pattern=r"^[0-9]{6}$")

    @model_validator(mode="after")
    def normalize_username(self):
        self.username = self.username.strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9._-]{2,31}", self.username):
            raise ValueError("Enter a valid username")
        return self


class UsernameRecoveryRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)

    @model_validator(mode="after")
    def normalize_email(self):
        self.email = self.email.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", self.email):
            raise ValueError("Enter a valid email address")
        return self


class UsernameRecoveryVerifyRequest(UsernameRecoveryRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


class AdminIdRecoveryVerifyRequest(UsernameRecoveryRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


class UsernameRecoveryLinkRequest(BaseModel):
    access_token: str = Field(min_length=20, max_length=8192)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=2048)
    portal: str = Field(pattern=r"^(business|administrator)$")
    business_id: str | None = Field(default=None, min_length=36, max_length=36)
    branch_id: str | None = Field(default=None, min_length=36, max_length=36)
    position: str = Field(min_length=2, max_length=100)


class PasswordResetRequest(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class MfaEnrollmentVerificationRequest(BaseModel):
    factor_id: str = Field(pattern=r"^[0-9a-fA-F-]{36}$")
    code: str = Field(pattern=r"^[0-9]{6}$")


class AdminLoginRequest(BaseModel):
    nynsa_id: str = Field(min_length=13, max_length=13)
    password: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def normalize_nynsa_id(self):
        self.nynsa_id = self.nynsa_id.strip().upper()
        if not re.fullmatch(
            r"NYN-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{4}-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{4}",
            self.nynsa_id,
        ):
            raise ValueError("Enter a valid NYNSA ID")
        return self


AdminPosition = Literal[
    "CEO",
    "CTO",
    "COO",
    "CFO",
    "Head of Marketing & Communications",
]

AdminDepartment = Literal["engineering", "operations", "marketing"]
AdminWorkStatus = Literal["planned", "in_progress", "blocked", "completed", "cancelled"]
AdminWorkPriority = Literal["low", "normal", "high", "urgent"]

ADMIN_DEPARTMENT_POSITIONS = {
    "engineering": "CTO",
    "operations": "COO",
    "marketing": "Head of Marketing & Communications",
}
ADMIN_POSITIONS = frozenset({
    "CEO",
    "CTO",
    "COO",
    "CFO",
    "Head of Marketing & Communications",
})


class AdminBootstrapRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    username: str = Field(min_length=3, max_length=32)
    display_name: str = Field(min_length=2, max_length=120)
    position: AdminPosition
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)
    bootstrap_key: str = Field(min_length=32, max_length=256)

    @model_validator(mode="after")
    def validate_bootstrap_credentials(self):
        self.email = self.email.strip().lower()
        self.username = self.username.strip().lower()
        self.display_name = " ".join(self.display_name.split())
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", self.email):
            raise ValueError("Enter a valid administrator email address")
        if not re.fullmatch(r"[a-z][a-z0-9._-]{2,31}", self.username):
            raise ValueError("Username must start with a letter and use 3-32 letters, numbers, dots, underscores or hyphens")
        if not (
            any(character.islower() for character in self.password)
            and any(character.isupper() for character in self.password)
            and any(character.isdigit() for character in self.password)
            and any(not character.isalnum() for character in self.password)
        ):
            raise ValueError(
                "Password must include lowercase, uppercase, numeric, and symbol characters"
            )
        return self


class AdminProfileUpdateRequest(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)
    username: str = Field(min_length=3, max_length=32)

    @model_validator(mode="after")
    def normalize_profile(self):
        self.display_name = " ".join(self.display_name.split())
        self.username = self.username.strip().lower()
        if len(self.display_name) < 2:
            raise ValueError("Enter a valid display name")
        if not re.fullmatch(r"[a-z][a-z0-9._-]{2,31}", self.username):
            raise ValueError("Enter a valid username")
        return self


class AdminRecoveryEmailRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)

    @model_validator(mode="after")
    def normalize_email(self):
        self.email = self.email.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", self.email):
            raise ValueError("Enter a valid recovery email address")
        return self


class AdminAnnouncementRequest(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    body: str = Field(min_length=10, max_length=10000)

    @model_validator(mode="after")
    def normalize_announcement(self):
        self.title = self.title.strip()
        self.body = self.body.strip()
        if len(self.title) < 3 or len(self.body) < 10:
            raise ValueError("Announcement title or message is too short")
        return self


class AdminWorkItemRequest(BaseModel):
    department: AdminDepartment
    item_type: str = Field(min_length=3, max_length=32)
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=10000)
    parent_id: UUID | None = None
    status: AdminWorkStatus = "planned"
    priority: AdminWorkPriority = "normal"
    assignee: str | None = Field(default=None, max_length=120)
    starts_at: date | None = None
    due_at: date | None = None

    @model_validator(mode="after")
    def normalize_work_item(self):
        allowed_types = {
            "engineering": {"project", "task", "milestone", "issue", "resource"},
            "operations": {"project", "task", "process", "issue"},
            "marketing": {"campaign", "task", "calendar_event", "content_plan", "resource"},
        }
        self.item_type = self.item_type.strip().lower()
        self.title = self.title.strip()
        self.description = self.description.strip()
        self.assignee = self.assignee.strip() if self.assignee else None
        if self.item_type not in allowed_types[self.department]:
            raise ValueError("The item type is not available for this department")
        if len(self.title) < 3:
            raise ValueError("Enter a valid title")
        if self.starts_at and self.due_at and self.due_at < self.starts_at:
            raise ValueError("The due date must not precede the start date")
        return self


class AdminFinancialRecordRequest(BaseModel):
    record_type: Literal["revenue", "expenditure", "budget", "commitment"]
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=10000)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
    record_date: date
    period_start: date | None = None
    period_end: date | None = None
    reference: str | None = Field(default=None, max_length=200)
    status: Literal["planned", "recorded", "void"] = "recorded"

    @model_validator(mode="after")
    def normalize_financial_record(self):
        self.title = self.title.strip()
        self.description = self.description.strip()
        self.currency = self.currency.strip().upper()
        self.reference = self.reference.strip() if self.reference else None
        if len(self.title) < 3 or not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("Enter a valid title and three-letter currency code")
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValueError("The period end must not precede the period start")
        return self


class AdminCampaignMetricRequest(BaseModel):
    campaign_id: UUID
    metric_name: str = Field(min_length=2, max_length=100)
    metric_value: Decimal = Field(ge=0, max_digits=16, decimal_places=4)
    unit: str = Field(min_length=1, max_length=24)
    measured_at: date
    source: str = Field(min_length=3, max_length=200)

    @model_validator(mode="after")
    def normalize_campaign_metric(self):
        self.metric_name = self.metric_name.strip()
        self.unit = self.unit.strip()
        self.source = self.source.strip()
        if len(self.metric_name) < 2 or len(self.unit) < 1 or len(self.source) < 3:
            raise ValueError("Enter a metric, unit, and source")
        return self


class AdminNotificationCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    body: str = Field(min_length=10, max_length=10000)
    audience_positions: list[AdminPosition] = Field(min_length=1, max_length=5)
    status: Literal["draft", "published"] = "draft"

    @model_validator(mode="after")
    def normalize_notification(self):
        self.title = self.title.strip()
        self.body = self.body.strip()
        self.audience_positions = list(dict.fromkeys(self.audience_positions))
        if len(self.title) < 3 or len(self.body) < 10:
            raise ValueError("Notification title or message is too short")
        return self


class AdminNotificationUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=160)
    body: str | None = Field(default=None, min_length=10, max_length=10000)
    audience_positions: list[AdminPosition] | None = Field(default=None, min_length=1, max_length=5)
    status: Literal["draft", "published", "withdrawn"] | None = None

    @model_validator(mode="after")
    def normalize_notification_update(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one notification field")
        for field in ("title", "body", "audience_positions", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field.replace('_', ' ').capitalize()} cannot be empty")
        if self.title is not None:
            self.title = self.title.strip()
            if len(self.title) < 3:
                raise ValueError("Notification title is too short")
        if self.body is not None:
            self.body = self.body.strip()
            if len(self.body) < 10:
                raise ValueError("Notification message is too short")
        if self.audience_positions is not None:
            self.audience_positions = list(dict.fromkeys(self.audience_positions))
        return self


class BusinessLoginRequest(BaseModel):
    business_id: str | None = Field(default=None, min_length=10, max_length=10)
    business_name: str = Field(min_length=2, max_length=160)
    position: str = Field(min_length=2, max_length=100)
    login_id: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    mfa_code: str | None = Field(default=None, pattern=r"^[0-9]{6}$")

    @model_validator(mode="after")
    def validate_business_uid(self):
        role = " ".join(self.position.casefold().split())
        if role in ("owner", "manager") and self.business_id is None:
            raise ValueError("Business UID is required for owners and managers")
        if self.business_id is not None and (
            not self.business_id.isascii() or not self.business_id.isdigit()
        ):
            raise ValueError("Business UID must contain ten digits")
        return self


class MfaEnrollmentRequired(Exception):
    def __init__(self, session: dict):
        self.session = session


class InvitationRequest(BaseModel):
    employee_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=3, max_length=254)
    username: str = Field(min_length=3, max_length=32)
    role_key: str

    @model_validator(mode="after")
    def normalize_invitation(self):
        self.username = self.username.strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9._-]{2,31}", self.username):
            raise ValueError("Enter a valid assigned username")
        return self


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.app_env == "production":
        missing = [
            name for name, value in (
                ("SUPABASE_URL", settings.supabase_url),
                ("SUPABASE_ANON_KEY", settings.supabase_anon_key),
                ("SUPABASE_SECRET_KEY", settings.supabase_secret_key),
            ) if not value
        ]
        if missing:
            raise RuntimeError(
                "Production startup blocked: required Supabase configuration is missing"
            )
    yield


settings = get_settings()
app = FastAPI(
    title="NYNSA TECH Platform API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if settings.app_env == "production" else "/docs",
    redoc_url=None if settings.app_env == "production" else "/redoc",
    openapi_url=None if settings.app_env == "production" else "/openapi.json",
)
store = InMemoryStore()
authorisation = AuthorisationService(store)
development_auth = InMemoryDevelopmentAuth(store.development_tokens)
supabase_auth = SupabaseAuthAdapter(
    settings.supabase_url,
    settings.supabase_anon_key,
    settings.supabase_secret_key,
    settings.supabase_jwt_secret,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    response.headers["Cache-Control"] = "no-store"
    if settings.app_env == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'self'; object-src 'none'; "
            "script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "font-src 'self'; connect-src 'self'; form-action 'self'; "
            "frame-ancestors 'none'; upgrade-insecure-requests"
        )
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Business-ID", "X-Branch-ID"],
)
app.add_exception_handler(PlatformError, platform_error_handler)


@app.exception_handler(RequestValidationError)
async def auth_validation_error_handler(request: Request, exc: RequestValidationError):
    if request.url.path.startswith("/api/v1/auth/"):
        return JSONResponse(
            status_code=401,
            content={"error": {"code": "AUTH_INVALID", "message": "Those details don’t match."}},
        )
    if request.url.path == "/api/v1/admin/bootstrap":
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "ADMIN_BOOTSTRAP_INVALID",
                    "message": (
                        "Check that you selected an available position; the username "
                        "starts with a letter and is 3-32 characters; the email is valid; "
                        "your name is 2-120 characters; both passwords match and are "
                        "8-128 characters with uppercase, lowercase, a number, and a "
                        "symbol; and the setup code is 32-256 characters."
                    ),
                }
            },
        )
    from fastapi.exception_handlers import request_validation_exception_handler
    return await request_validation_exception_handler(request, exc)


async def identity_from_header(
    authorization: str = Header(default="", alias="Authorization"),
    x_user_id: str = Header(default="", alias="X-User-ID"),
) -> str:
    if authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        if settings.app_env == "development":
            try:
                subject = await development_auth.verify_bearer_token(token)
            except AuthenticationError as exc:
                raise PlatformError(401, "UNAUTHENTICATED", str(exc)) from exc
            if subject in store.users:
                return subject
        try:
            claims = await supabase_auth.verify_access_token(token)
        except AuthenticationError as exc:
            raise PlatformError(401, "UNAUTHENTICATED", str(exc)) from exc
        subject = str(claims["sub"])
        if settings.app_env == "production":
            repository = platform_repository(authorization)
            try:
                active = await repository.is_active_session(
                    str(claims["session_id"]),
                    subject,
                )
                if not active:
                    raise PlatformError(401, "UNAUTHENTICATED", "Please sign in again.")
                profile = await repository.get_profile()
                if profile.get("disabled"):
                    raise PlatformError(
                        401,
                        "UNAUTHENTICATED",
                        "Your access is suspended. Contact your manager.",
                    )
            except RecordNotFound as exc:
                raise PlatformError(401, "UNAUTHENTICATED", "Please sign in again.") from exc
            except PlatformError:
                raise
            except (RepositoryError, httpx.HTTPError) as exc:
                raise PlatformError(
                    503,
                    "SESSION_CHECK_UNAVAILABLE",
                    "Session validation is unavailable.",
                ) from exc
            return subject
        if subject in store.users:
            return subject
        raise PlatformError(401, "UNAUTHENTICATED", "Unknown authenticated subject")
    if settings.app_env == "development" and x_user_id:
        if x_user_id not in store.users:
            raise PlatformError(401, "UNAUTHENTICATED", "A valid user identity is required")
        return x_user_id
    raise PlatformError(401, "UNAUTHENTICATED", "Authorization is required")


def platform_repository(authorization: str) -> SupabasePlatformRepository:
    token = authorization.removeprefix("Bearer ").strip()
    return SupabasePlatformRepository(
        settings.supabase_url,
        settings.supabase_anon_key,
        token,
        settings.supabase_secret_key,
    )


def system_repository() -> SupabasePlatformRepository:
    return SupabasePlatformRepository(
        settings.supabase_url,
        settings.supabase_anon_key,
        "",
        settings.supabase_secret_key,
    )


def request_ip(request: Request) -> str:
    client_host = request.client.host if request.client else ""
    try:
        peer_ip = ipaddress.ip_address(client_host)
    except ValueError as exc:
        raise PlatformError(
            503,
            "CLIENT_IP_UNAVAILABLE",
            "Client address validation is unavailable.",
        ) from exc
    try:
        trusted_proxy = any(
            peer_ip in ipaddress.ip_network(network, strict=False)
            for network in settings.trusted_proxy_ip_list
        )
    except ValueError as exc:
        raise PlatformError(
            503,
            "TRUSTED_PROXY_CONFIGURATION_INVALID",
            "Trusted proxy configuration is invalid.",
        ) from exc
    if trusted_proxy:
        forwarded = request.headers.get("x-forwarded-for", "").split(",", 1)[0].strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError as exc:
            raise PlatformError(
                503,
                "CLIENT_IP_UNAVAILABLE",
                "Forwarded client address validation is unavailable.",
            ) from exc
    return str(peer_ip)


def account_hash(identifier: str) -> str:
    return hmac.new(
        settings.supabase_secret_key.encode(),
        b"account:" + " ".join(identifier.casefold().split()).encode(),
        hashlib.sha256,
    ).hexdigest()


def address_hash(client_ip: str) -> str:
    return hmac.new(
        settings.supabase_secret_key.encode(),
        b"ip:" + client_ip.encode(),
        hashlib.sha256,
    ).hexdigest()


def normalized_label(value: str) -> str:
    return " ".join(value.casefold().split())


def log_auth_diagnostic(
    stage: str,
    outcome: str,
    http_status: int,
    error_category: str = "none",
) -> None:
    logger.info(
        "Authentication diagnostic stage=%s outcome=%s http_status=%s error_category=%s",
        stage,
        outcome,
        http_status,
        error_category,
    )


async def record_auth_event(
    request: Request,
    identifier: str,
    client_ip: str,
    result: str,
    action: str,
    *,
    actor_id: str | None = None,
    business_id: str | None = None,
    branch_id: str | None = None,
    metadata: dict | None = None,
) -> None:
    try:
        await system_repository().record_auth_event({
            "actor_id": actor_id,
            "business_id": business_id,
            "branch_id": branch_id,
            "action": action,
            "account_hash": account_hash(identifier),
            "ip_hash": address_hash(client_ip),
            "source_ip": client_ip,
            "device": request.headers.get("user-agent", "")[:500],
            "result": result,
            "metadata": metadata or {},
        })
    except (httpx.HTTPError, RepositoryError) as exc:
        logger.exception("Unable to record required authentication audit event")
        raise PlatformError(
            503,
            "AUDIT_UNAVAILABLE",
            "Authentication auditing is unavailable.",
        ) from exc


async def reject_login(
    request: Request,
    identifier: str,
    client_ip: str,
    action: str,
    *,
    actor_id: str | None = None,
    business_id: str | None = None,
    branch_id: str | None = None,
    metadata: dict | None = None,
) -> None:
    await record_auth_event(
        request,
        identifier,
        client_ip,
        "FAILURE",
        action,
        actor_id=actor_id,
        business_id=business_id,
        branch_id=branch_id,
        metadata=metadata,
    )
    raise PlatformError(401, "AUTH_INVALID", "Those details don’t match.")


async def check_signin_rate_limit(
    request: Request,
    identifier: str,
    client_ip: str,
) -> bool:
    try:
        return await system_repository().is_signin_rate_limited(
            account_hash(identifier),
            address_hash(client_ip),
        )
    except (httpx.HTTPError, RepositoryError) as exc:
        raise PlatformError(
            503,
            "RATE_LIMIT_UNAVAILABLE",
            "Sign-in protection is unavailable.",
        ) from exc


async def complete_mfa_if_required(
    session: dict,
    code: str | None,
    client_ip: str,
    required: bool,
    claims: dict | None = None,
) -> dict | None:
    token = session.get("access_token", "")
    if claims is None:
        claims = await supabase_auth.verify_access_token(token, client_ip)
    if not required or claims.get("aal") == "aal2":
        return session

    factors = await supabase_auth.list_mfa_factors(token, client_ip)
    if not factors:
        raise MfaEnrollmentRequired(session)
    if code is None:
        await supabase_auth.sign_out_locally(token, client_ip)
        return None

    factor_id = str(factors[0].get("id", ""))
    challenge_id = await supabase_auth.challenge_mfa(factor_id, token, client_ip)
    verified_session = await supabase_auth.verify_mfa(
        factor_id,
        challenge_id,
        code,
        token,
        client_ip,
    )
    verified_claims = await supabase_auth.verify_access_token(
        verified_session.get("access_token", ""),
        client_ip,
    )
    if verified_claims.get("aal") != "aal2":
        raise AuthenticationError("Those details don’t match.")
    return verified_session


async def user_requires_mfa(repository: SupabasePlatformRepository, user_id: str) -> bool:
    admin = await repository.get_platform_admin(user_id)
    if admin and admin.get("is_active"):
        return True

    memberships = await repository.list_memberships()
    for membership in memberships:
        business = membership.get("business") or {}
        if (
            normalized_label(membership.get("status", "")) != "active"
            or normalized_label(business.get("status", "")) != "active"
        ):
            continue
        if normalized_label(membership.get("role_key", "")) == "owner":
            return True
        for assignment in membership.get("branch_assignments", []):
            branch = assignment.get("branch") or {}
            if (
                normalized_label(assignment.get("role_key", "")) == "manager"
                and normalized_label(assignment.get("status", "active")) == "active"
                and normalized_label(branch.get("status", "")) == "active"
            ):
                return True
    return False


def matching_business_membership(
    memberships: list[dict],
    business_uid: str | None,
    business_name: str,
    requested_role: str,
    staff_id: str | None = None,
) -> tuple[dict, dict, list[dict]] | None:
    matches = []
    for membership in memberships:
        business = membership.get("business") or {}
        if (
            (business_uid is not None and business.get("business_uid") != business_uid)
            or (staff_id is not None and membership.get("staff_id") != staff_id)
            or normalized_label(business.get("display_name", "")) != normalized_label(business_name)
            or normalized_label(business.get("status", "")) != "active"
            or normalized_label(membership.get("status", "")) != "active"
        ):
            continue

        if requested_role == "owner":
            if membership.get("role_key") != "owner":
                continue
            branches = [
                branch for branch in business.get("branches", [])
                if normalized_label(branch.get("status", "active")) == "active"
            ]
        else:
            assignments = [
                assignment
                for assignment in membership.get("branch_assignments", [])
                if assignment.get("role_key") == requested_role
                and normalized_label(assignment.get("status", "")) == "active"
                and normalized_label((assignment.get("branch") or {}).get("status", "")) == "active"
            ]
            if not assignments:
                continue
            branches = [assignment["branch"] for assignment in assignments]

        matches.append((business, membership, branches))
    return matches[0] if len(matches) == 1 else None


def valid_membership_role(
    membership: dict,
    requested_role: str,
    branch_id: str | None,
) -> bool:
    if normalized_label(membership.get("status", "")) != "active":
        return False
    business = membership.get("business") or {}
    if requested_role == "owner":
        if membership.get("role_key") != "owner":
            return False
        branches = business.get("branches", [])
        return branch_id is None or any(
            branch.get("id") == branch_id
            and normalized_label(branch.get("status", "")) == "active"
            for branch in branches
        )

    return any(
        assignment.get("role_key") == requested_role
        and normalized_label(assignment.get("status", "")) == "active"
        and (assignment.get("branch") or {}).get("id") == branch_id
        and normalized_label((assignment.get("branch") or {}).get("status", "")) == "active"
        for assignment in membership.get("branch_assignments", [])
    ) if branch_id else any(
        assignment.get("role_key") == requested_role
        and normalized_label(assignment.get("status", "")) == "active"
        and normalized_label((assignment.get("branch") or {}).get("status", "")) == "active"
        for assignment in membership.get("branch_assignments", [])
    )


async def active_account_profile(repository: SupabasePlatformRepository) -> dict | None:
    try:
        profile = await repository.get_profile()
    except RecordNotFound:
        return None
    if profile.get("disabled"):
        return None
    return profile


def username_login_contexts(memberships: list[dict]) -> list[dict[str, str]]:
    contexts: dict[tuple[str, str], dict[str, str]] = {}
    for membership in memberships:
        business = membership.get("business") or {}
        business_uid = business.get("business_uid")
        business_name = business.get("display_name")
        if (
            not business_uid
            or not business_name
            or normalized_label(business.get("status", "")) != "active"
            or normalized_label(membership.get("status", "")) != "active"
        ):
            continue

        roles = set()
        if normalized_label(membership.get("role_key", "")) == "owner":
            roles.add("owner")
        else:
            for assignment in membership.get("branch_assignments", []):
                branch = assignment.get("branch") or {}
                role = normalized_label(assignment.get("role_key", ""))
                if (
                    role
                    and normalized_label(assignment.get("status", "")) == "active"
                    and normalized_label(branch.get("status", "")) == "active"
                ):
                    roles.add(role)

        for role in roles:
            key = (str(business_uid), role)
            contexts[key] = {
                "business_uid": str(business_uid),
                "position": role,
                "business_name": str(business_name),
                "label": f"{business_name} - {role.title()}",
            }
    return list(contexts.values())


async def sign_out_unreleased_session(session: dict, client_ip: str) -> None:
    token = session.get("access_token")
    if not token:
        return
    try:
        await supabase_auth.sign_out_locally(token, client_ip)
    except (AuthenticationError, httpx.HTTPError):
        logger.exception("Unable to revoke an authentication session that was not issued")


def email_otp_verified(claims: dict) -> bool:
    amr = claims.get("amr")
    return isinstance(amr, list) and any(
        isinstance(method, dict) and method.get("method") == "otp"
        for method in amr
    )


@app.get("/api/v1/health")
def health():
    return {
        "status": "ok",
        "environment": settings.app_env,
        "database": "not_configured" if not settings.supabase_configured else "configured",
    }


@app.get("/health")
def render_health():
    return health()


async def probe_database() -> bool:
    if not settings.supabase_server_configured:
        return False
    async with httpx.AsyncClient(timeout=5) as client:
        response = await client.get(
            f"{settings.supabase_url.rstrip('/')}/rest/v1/products",
            headers={
                "apikey": settings.supabase_secret_key,
                "Authorization": f"Bearer {settings.supabase_secret_key}",
                "Accept-Profile": "nynsa",
            },
            params={"select": "id", "limit": "1"},
        )
    return 200 <= response.status_code < 300


@app.get("/api/v1/ready")
async def readiness():
    database_status = "not_configured"
    if settings.supabase_server_configured:
        database_status = "configured"
        if settings.app_env == "production":
            try:
                database_status = "reachable" if await probe_database() else "unreachable"
            except httpx.HTTPError:
                database_status = "unreachable"
    elif settings.supabase_configured:
        database_status = "server_credentials_missing"
    if settings.app_env == "production" and database_status != "reachable":
        raise PlatformError(503, "DATABASE_UNAVAILABLE", "Persistent database is not reachable")
    return {
        "status": "ready",
        "supabase": "configured" if settings.supabase_configured else "not_configured",
        "database": database_status,
        "groq": "configured" if bool(settings.groq_api_key) else "not_configured",
        "mode": "supabase_persistent" if settings.app_env == "production" else "in_memory_development",
    }


@app.get("/api/v1/public/auth-config")
def public_auth_config():
    if not settings.supabase_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Supabase Auth is not configured")
    return {
        "supabase_url": settings.supabase_url,
        "publishable_key": settings.supabase_anon_key,
    }


@app.get("/api/v1/me")
async def me(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    try:
        profile = await account(authorization=authorization, user_id=user_id)
    except PlatformError as exc:
        category = {
            401: "unauthenticated",
            403: "permission_denied",
            404: "account_not_found",
            503: "upstream_unavailable",
        }.get(exc.status_code, "request_failed")
        log_auth_diagnostic(
            "session_account_lookup",
            "failure",
            exc.status_code,
            category,
        )
        raise
    log_auth_diagnostic("session_account_lookup", "success", 200)
    return profile


@app.post("/api/v1/auth/signup")
async def auth_signup(payload: EmailPasswordRequest):
    raise PlatformError(
        403,
        "INVITATION_REQUIRED",
        "Accounts can only be created by invitation.",
    )


@app.post("/api/v1/auth/login")
async def auth_login(payload: UsernameLoginRequest, request: Request):
    return await username_login(payload, request)


@app.post("/api/v1/auth/username/login")
async def username_login(payload: UsernameLoginRequest, request: Request):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Sign-in is not configured.")

    client_ip = request_ip(request)
    username = payload.username
    if await check_signin_rate_limit(request, username, client_ip):
        await record_auth_event(
            request,
            username,
            client_ip,
            "REFUSED",
            "authentication.username_sign_in_rate_limited",
        )
        raise PlatformError(401, "AUTH_INVALID", "Those details don’t match.")

    probe_session: dict = {}
    try:
        email = await system_repository().resolve_username_email(username)
        if not email:
            await reject_login(
                request,
                username,
                client_ip,
                "authentication.username_sign_in_failed",
            )
        email = email.strip().lower()
        if await check_signin_rate_limit(request, email, client_ip):
            await record_auth_event(
                request,
                username,
                client_ip,
                "REFUSED",
                "authentication.username_sign_in_rate_limited",
            )
            raise PlatformError(401, "AUTH_INVALID", "Those details don’t match.")

        probe_session = await supabase_auth.sign_in_with_password(
            email,
            payload.password,
            client_ip,
        )
        claims = await supabase_auth.verify_access_token(
            probe_session["access_token"],
            client_ip,
        )
        user_id = str(claims["sub"])
        repository = platform_repository(f"Bearer {probe_session['access_token']}")
        if not await repository.is_active_session(str(claims["session_id"]), user_id):
            await sign_out_unreleased_session(probe_session, client_ip)
            return await reject_login(
                request,
                username,
                client_ip,
                "authentication.username_sign_in_failed",
                actor_id=user_id,
            )
        profile = await active_account_profile(repository)
        if not profile:
            await sign_out_unreleased_session(probe_session, client_ip)
            return await reject_login(
                request,
                username,
                client_ip,
                "authentication.username_sign_in_failed",
                actor_id=user_id,
            )
        admin = await repository.get_platform_admin(user_id)
        contexts = username_login_contexts(await repository.list_memberships())
    except PlatformError:
        await sign_out_unreleased_session(probe_session, client_ip)
        raise
    except AuthenticationError:
        await sign_out_unreleased_session(probe_session, client_ip)
        await reject_login(
            request,
            username,
            client_ip,
            "authentication.username_sign_in_failed",
        )
    except (RepositoryError, httpx.HTTPError) as exc:
        await sign_out_unreleased_session(probe_session, client_ip)
        raise PlatformError(
            503,
            "AUTHORIZATION_UNAVAILABLE",
            "Account access could not be verified.",
        ) from exc

    await sign_out_unreleased_session(probe_session, client_ip)
    if admin and admin.get("is_active") and not contexts:
        await reject_login(
            request,
            username,
            client_ip,
            "authentication.username_sign_in_failed",
            actor_id=user_id,
        )

    if payload.business_uid or payload.position:
        selected = next(
            (
                item for item in contexts
                if item["business_uid"] == payload.business_uid
                and item["position"] == normalized_label(payload.position or "")
            ),
            None,
        )
        if not selected:
            await reject_login(
                request,
                username,
                client_ip,
                "authentication.username_sign_in_failed",
                actor_id=user_id,
            )
    elif len(contexts) > 1:
        await record_auth_event(
            request,
            username,
            client_ip,
            "REFUSED",
            "authentication.username_context_selection_required",
            actor_id=user_id,
        )
        return {"context_required": True, "contexts": contexts}
    elif contexts:
        selected = contexts[0]
    else:
        await reject_login(
            request,
            username,
            client_ip,
            "authentication.username_sign_in_failed",
            actor_id=user_id,
        )

    return await business_login(
        BusinessLoginRequest(
            business_id=selected["business_uid"],
            business_name=selected["business_name"],
            position=selected["position"],
            login_id=email,
            password=payload.password,
            mfa_code=payload.mfa_code,
        ),
        request,
    )


@app.post("/api/v1/auth/recover")
async def auth_recover(payload: RecoveryRequest, request: Request):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Password recovery is not configured.")
    client_ip = request_ip(request)
    try:
        recovery_redirect = f"{settings.recovery_frontend_origin.rstrip('/')}/"
        await supabase_auth.recover_password(
            payload.email.strip().lower(),
            client_ip,
            recovery_redirect,
        )
    except AuthenticationError as exc:
        raise PlatformError(503, "RECOVERY_UNAVAILABLE", "Password recovery is unavailable.") from exc
    await record_auth_event(
        request,
        payload.email,
        client_ip,
        "SUCCESS",
        "authentication.password_recovery_requested",
    )
    return {"message": "If the account exists, password reset instructions will be sent."}


@app.post("/api/v1/auth/username/recover")
async def username_recovery_start(payload: UsernameRecoveryRequest, request: Request):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Username recovery is not configured.")
    client_ip = request_ip(request)
    if not await check_signin_rate_limit(request, payload.email, client_ip):
        try:
            recovery_redirect = (
                f"{settings.recovery_frontend_origin.rstrip('/')}/"
            )
            sent = await supabase_auth.send_email_otp(
                payload.email,
                client_ip,
                recovery_redirect,
            )
            await record_auth_event(
                request,
                payload.email,
                client_ip,
                "SUCCESS" if sent else "REFUSED",
                "authentication.username_recovery_requested",
            )
        except (AuthenticationError, httpx.HTTPError) as exc:
            raise PlatformError(
                503,
                "USERNAME_RECOVERY_UNAVAILABLE",
                "Username recovery is unavailable right now.",
            ) from exc
    else:
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "REFUSED",
            "authentication.username_recovery_rate_limited",
        )
    return {
        "message": "If that address is registered, check your email for a verification code or sign-in link."
    }


@app.post("/api/v1/auth/username/recover/verify")
async def username_recovery_verify(
    payload: UsernameRecoveryVerifyRequest,
    request: Request,
):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Username recovery is not configured.")
    client_ip = request_ip(request)
    if await check_signin_rate_limit(request, payload.email, client_ip):
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "REFUSED",
            "authentication.username_recovery_rate_limited",
        )
        raise PlatformError(
            401,
            "USERNAME_RECOVERY_INVALID",
            "That verification code is invalid or expired.",
        )
    session: dict = {}
    try:
        session = await supabase_auth.verify_email_otp(
            payload.email,
            payload.code,
            client_ip,
        )
        claims = await supabase_auth.verify_access_token(
            session["access_token"],
            client_ip,
        )
        if (
            normalized_label(str(claims.get("email", ""))) != normalized_label(payload.email)
            or not email_otp_verified(claims)
        ):
            raise AuthenticationError("The verification code is invalid or expired.")
        username = await system_repository().get_username_for_user(str(claims["sub"]))
        if not username:
            raise AuthenticationError("The verification code is invalid or expired.")
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "SUCCESS",
            "authentication.username_recovery_completed",
            actor_id=str(claims["sub"]),
        )
        return {"username": username}
    except AuthenticationError as exc:
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "FAILURE",
            "authentication.username_recovery_failed",
        )
        raise PlatformError(
            401,
            "USERNAME_RECOVERY_INVALID",
            "That verification code is invalid or expired.",
        ) from exc
    except (RepositoryError, httpx.HTTPError) as exc:
        raise PlatformError(
            503,
            "USERNAME_RECOVERY_UNAVAILABLE",
            "Username recovery is unavailable right now.",
        ) from exc
    finally:
        await sign_out_unreleased_session(session, client_ip)


@app.post("/api/v1/auth/username/recover/verify-link")
async def username_recovery_verify_link(
    payload: UsernameRecoveryLinkRequest,
    request: Request,
):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Username recovery is not configured.")
    client_ip = request_ip(request)
    session = {"access_token": payload.access_token}
    try:
        claims = await supabase_auth.verify_access_token(payload.access_token, client_ip)
        username = await system_repository().get_username_for_user(str(claims["sub"]))
        if not username:
            raise AuthenticationError("The verification link is invalid or expired.")
        identifier = str(claims.get("email") or claims["sub"])
        try:
            await supabase_auth.sign_out_locally(payload.access_token, client_ip)
        except (AuthenticationError, httpx.HTTPError) as exc:
            logger.exception(
                "Unable to revoke the temporary username-recovery Auth session",
                extra={"user_id": str(claims["sub"])},
            )
            raise PlatformError(
                503,
                "USERNAME_RECOVERY_UNAVAILABLE",
                "Username recovery is unavailable right now.",
            ) from exc
        session = {}
        await record_auth_event(
            request,
            identifier,
            client_ip,
            "SUCCESS",
            "authentication.username_recovery_completed",
            actor_id=str(claims["sub"]),
        )
        return {"username": username}
    except AuthenticationError as exc:
        raise PlatformError(
            401,
            "USERNAME_RECOVERY_INVALID",
            "That verification link is invalid or expired.",
        ) from exc
    except (RepositoryError, httpx.HTTPError) as exc:
        raise PlatformError(
            503,
            "USERNAME_RECOVERY_UNAVAILABLE",
            "Username recovery is unavailable right now.",
        ) from exc
    finally:
        await sign_out_unreleased_session(session, client_ip)


@app.post("/api/v1/auth/admin/id-recovery")
async def admin_id_recovery_start(
    payload: UsernameRecoveryRequest,
    request: Request,
):
    if not settings.supabase_server_configured:
        raise PlatformError(
            503,
            "ADMIN_ID_RECOVERY_UNAVAILABLE",
            "NYNSA ID recovery is unavailable right now.",
        )
    client_ip = request_ip(request)
    if not await check_signin_rate_limit(request, payload.email, client_ip):
        try:
            recovery_redirect = (
                f"{settings.recovery_frontend_origin.rstrip('/')}/admin-login.html"
            )
            sent = await supabase_auth.send_email_otp(
                payload.email,
                client_ip,
                recovery_redirect,
            )
            await record_auth_event(
                request,
                payload.email,
                client_ip,
                "SUCCESS" if sent else "REFUSED",
                "authentication.admin_id_recovery_requested",
            )
        except (AuthenticationError, httpx.HTTPError) as exc:
            raise PlatformError(
                503,
                "ADMIN_ID_RECOVERY_UNAVAILABLE",
                "NYNSA ID recovery is unavailable right now.",
            ) from exc
    else:
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "REFUSED",
            "authentication.admin_id_recovery_rate_limited",
        )
    return {
        "message": "If the address belongs to an administrator, check it for an ID verification code or sign-in link."
    }


@app.post("/api/v1/auth/admin/id-recovery/verify")
async def admin_id_recovery_verify(
    payload: AdminIdRecoveryVerifyRequest,
    request: Request,
):
    if not settings.supabase_server_configured:
        raise PlatformError(
            503,
            "ADMIN_ID_RECOVERY_UNAVAILABLE",
            "NYNSA ID recovery is unavailable right now.",
        )
    client_ip = request_ip(request)
    if await check_signin_rate_limit(request, payload.email, client_ip):
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "REFUSED",
            "authentication.admin_id_recovery_rate_limited",
        )
        raise PlatformError(
            401,
            "ADMIN_ID_RECOVERY_INVALID",
            "That verification code is invalid or expired.",
        )
    session: dict = {}
    try:
        session = await supabase_auth.verify_email_otp(
            payload.email,
            payload.code,
            client_ip,
        )
        claims = await supabase_auth.verify_access_token(
            session["access_token"],
            client_ip,
        )
        if normalized_label(str(claims.get("email", ""))) != normalized_label(payload.email):
            raise AuthenticationError("The verification code is invalid or expired.")
        nynsa_id = await system_repository().get_platform_admin_nynsa_id_for_user(
            str(claims["sub"])
        )
        if not nynsa_id:
            raise AuthenticationError("The verification code is invalid or expired.")
        try:
            await supabase_auth.sign_out_locally(session["access_token"], client_ip)
        except (AuthenticationError, httpx.HTTPError) as exc:
            logger.exception(
                "Unable to revoke the temporary NYNSA ID recovery session",
                extra={"user_id": str(claims["sub"])},
            )
            raise PlatformError(
                503,
                "ADMIN_ID_RECOVERY_UNAVAILABLE",
                "NYNSA ID recovery is unavailable right now.",
            ) from exc
        session = {}
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "SUCCESS",
            "authentication.admin_id_recovery_completed",
            actor_id=str(claims["sub"]),
        )
        return {"nynsa_id": nynsa_id}
    except AuthenticationError as exc:
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "FAILURE",
            "authentication.admin_id_recovery_failed",
        )
        raise PlatformError(
            401,
            "ADMIN_ID_RECOVERY_INVALID",
            "That verification code is invalid or expired.",
        ) from exc
    except (RepositoryError, httpx.HTTPError) as exc:
        raise PlatformError(
            503,
            "ADMIN_ID_RECOVERY_UNAVAILABLE",
            "NYNSA ID recovery is unavailable right now.",
        ) from exc
    finally:
        await sign_out_unreleased_session(session, client_ip)


@app.post("/api/v1/auth/admin/id-recovery/verify-link")
async def admin_id_recovery_verify_link(
    payload: UsernameRecoveryLinkRequest,
    request: Request,
):
    if not settings.supabase_server_configured:
        raise PlatformError(
            503,
            "ADMIN_ID_RECOVERY_UNAVAILABLE",
            "NYNSA ID recovery is unavailable right now.",
        )
    client_ip = request_ip(request)
    session = {"access_token": payload.access_token}
    try:
        claims = await supabase_auth.verify_access_token(
            payload.access_token,
            client_ip,
        )
        if not email_otp_verified(claims):
            raise AuthenticationError("The verification link is invalid or expired.")
        subject = str(claims["sub"])
        nynsa_id = await system_repository().get_platform_admin_nynsa_id_for_user(subject)
        if not nynsa_id:
            raise AuthenticationError("The verification link is invalid or expired.")
        if await check_signin_rate_limit(request, subject, client_ip):
            raise AuthenticationError("The verification link is invalid or expired.")
        try:
            await supabase_auth.sign_out_locally(payload.access_token, client_ip)
        except (AuthenticationError, httpx.HTTPError) as exc:
            logger.exception(
                "Unable to revoke the temporary NYNSA ID recovery session",
                extra={"user_id": subject},
            )
            raise PlatformError(
                503,
                "ADMIN_ID_RECOVERY_UNAVAILABLE",
                "NYNSA ID recovery is unavailable right now.",
            ) from exc
        session = {}
        await record_auth_event(
            request,
            subject,
            client_ip,
            "SUCCESS",
            "authentication.admin_id_recovery_completed",
            actor_id=subject,
        )
        return {"nynsa_id": nynsa_id}
    except AuthenticationError as exc:
        raise PlatformError(
            401,
            "ADMIN_ID_RECOVERY_INVALID",
            "That verification link is invalid or expired.",
        ) from exc
    except (RepositoryError, httpx.HTTPError) as exc:
        raise PlatformError(
            503,
            "ADMIN_ID_RECOVERY_UNAVAILABLE",
            "NYNSA ID recovery is unavailable right now.",
        ) from exc
    finally:
        await sign_out_unreleased_session(session, client_ip)


@app.post("/api/v1/auth/mfa/enroll")
async def auth_mfa_enroll(
    request: Request,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Authenticator setup is unavailable.")

    client_ip = request_ip(request)
    token = authorization.removeprefix("Bearer ").strip()
    identifier = user_id
    try:
        claims = await supabase_auth.verify_access_token(token, client_ip)
        identifier = normalized_label(str(claims.get("email") or user_id))
        repository = platform_repository(authorization)
        profile = await active_account_profile(repository)
        if (
            str(claims.get("sub")) != user_id
            or not profile
            or profile.get("disabled")
            or claims.get("aal") == "aal2"
            or not await user_requires_mfa(repository, user_id)
        ):
            await record_auth_event(
                request,
                identifier,
                client_ip,
                "REFUSED",
                "authentication.mfa_enrollment_refused",
                actor_id=user_id,
            )
            raise PlatformError(403, "MFA_ENROLLMENT_DENIED", "Authenticator setup is not available.")

        enrollment = await supabase_auth.enroll_totp(token, client_ip)
        try:
            await record_auth_event(
                request,
                user_id,
                client_ip,
                "SUCCESS",
                "authentication.mfa_enrollment_started",
                actor_id=user_id,
            )
        except PlatformError:
            await sign_out_unreleased_session({"access_token": token}, client_ip)
            raise
        return enrollment
    except PlatformError:
        await sign_out_unreleased_session({"access_token": token}, client_ip)
        raise
    except AuthenticationError as exc:
        await sign_out_unreleased_session({"access_token": token}, client_ip)
        await record_auth_event(
            request,
            identifier,
            client_ip,
            "FAILURE",
            "authentication.mfa_enrollment_failed",
            actor_id=user_id,
        )
        raise PlatformError(401, "MFA_ENROLLMENT_FAILED", "Authenticator setup could not be started.") from exc
    except (RepositoryError, httpx.HTTPError) as exc:
        raise PlatformError(503, "AUTHORIZATION_UNAVAILABLE", "Authenticator setup is unavailable.") from exc


@app.post("/api/v1/auth/mfa/verify-enrollment")
async def auth_mfa_verify_enrollment(
    payload: MfaEnrollmentVerificationRequest,
    request: Request,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Authenticator setup is unavailable.")

    client_ip = request_ip(request)
    token = authorization.removeprefix("Bearer ").strip()
    identifier = user_id
    try:
        claims = await supabase_auth.verify_access_token(token, client_ip)
        identifier = normalized_label(str(claims.get("email") or user_id))
        if str(claims.get("sub")) != user_id:
            raise PlatformError(403, "MFA_ENROLLMENT_DENIED", "Authenticator setup is not available.")
        if await check_signin_rate_limit(request, identifier, client_ip):
            await record_auth_event(
                request,
                identifier,
                client_ip,
                "REFUSED",
                "authentication.mfa_enrollment_rate_limited",
                actor_id=user_id,
            )
            raise PlatformError(401, "MFA_ENROLLMENT_FAILED", "The authenticator code could not be verified.")
        repository = platform_repository(authorization)
        profile = await active_account_profile(repository)
        if (
            not profile
            or profile.get("disabled")
            or claims.get("aal") == "aal2"
            or not await user_requires_mfa(repository, user_id)
        ):
            await record_auth_event(
                request,
                identifier,
                client_ip,
                "REFUSED",
                "authentication.mfa_enrollment_refused",
                actor_id=user_id,
            )
            raise PlatformError(403, "MFA_ENROLLMENT_DENIED", "Authenticator setup is not available.")

        challenge_id = await supabase_auth.challenge_mfa(
            payload.factor_id,
            token,
            client_ip,
        )
        session = await supabase_auth.verify_mfa(
            payload.factor_id,
            challenge_id,
            payload.code,
            token,
            client_ip,
        )
        verified_claims = await supabase_auth.verify_access_token(
            session.get("access_token", ""),
            client_ip,
        )
        if verified_claims.get("aal") != "aal2":
            await sign_out_unreleased_session(session, client_ip)
            raise AuthenticationError("The authenticator could not be verified.")

        verified_repository = platform_repository(
            f"Bearer {session['access_token']}"
        )
        verified_profile = await active_account_profile(verified_repository)
        if (
            not verified_profile
            or verified_profile.get("disabled")
            or not await user_requires_mfa(verified_repository, user_id)
        ):
            await sign_out_unreleased_session(session, client_ip)
            raise AuthenticationError("The account is no longer eligible for access.")

        await record_auth_event(
            request,
            user_id,
            client_ip,
            "SUCCESS",
            "authentication.mfa_enrollment_verified",
            actor_id=user_id,
        )
        return {
            "access_token": session["access_token"],
            "refresh_token": session.get("refresh_token"),
        }
    except PlatformError:
        await sign_out_unreleased_session(
            locals().get("session", {"access_token": token}),
            client_ip,
        )
        raise
    except AuthenticationError as exc:
        await sign_out_unreleased_session(locals().get("session", {}), client_ip)
        await record_auth_event(
            request,
            identifier,
            client_ip,
            "FAILURE",
            "authentication.mfa_enrollment_failed",
            actor_id=user_id,
        )
        raise PlatformError(401, "MFA_ENROLLMENT_FAILED", "The authenticator code could not be verified.") from exc
    except (RepositoryError, httpx.HTTPError) as exc:
        await sign_out_unreleased_session(locals().get("session", {}), client_ip)
        raise PlatformError(503, "AUTHORIZATION_UNAVAILABLE", "Authenticator setup is unavailable.") from exc


@app.post("/api/v1/auth/logout")
async def auth_logout(
    request: Request,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "development":
        return {"status": "signed_out"}
    client_ip = request_ip(request)
    token = authorization.removeprefix("Bearer ").strip()
    try:
        await supabase_auth.sign_out_locally(token, client_ip)
    except (AuthenticationError, httpx.HTTPError) as exc:
        raise PlatformError(503, "LOGOUT_UNAVAILABLE", "The session could not be ended.") from exc
    await record_auth_event(
        request,
        user_id,
        client_ip,
        "SUCCESS",
        "authentication.logout",
        actor_id=user_id,
    )
    return {"status": "signed_out"}


@app.post("/api/v1/auth/refresh")
async def auth_refresh(payload: RefreshRequest, request: Request):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Session refresh is not configured.")
    client_ip = request_ip(request)
    subscription_active = True
    try:
        session = await supabase_auth.refresh_session(payload.refresh_token, client_ip)
        claims = await supabase_auth.verify_access_token(session["access_token"], client_ip)
        repository = platform_repository(f"Bearer {session['access_token']}")
        user_id = str(claims["sub"])
        if not await repository.is_active_session(str(claims["session_id"]), user_id):
            raise AuthenticationError("Please sign in again.")

        profile = await active_account_profile(repository)
        if not profile or profile.get("disabled"):
            raise AuthenticationError("Please sign in again.")

        if payload.portal == "administrator":
            admin = await repository.get_platform_admin(user_id)
            if (
                not admin
                or not admin.get("is_active")
                or normalized_label(admin.get("position", "")) != normalized_label(payload.position)
            ):
                raise AuthenticationError("Please sign in again.")
        else:
            memberships = await repository.list_memberships()
            membership = next(
                (
                    item for item in memberships
                    if (item.get("business") or {}).get("id") == payload.business_id
                ),
                None,
            )
            role = normalized_label(payload.position)
            if not membership:
                raise AuthenticationError("Please sign in again.")
            business = membership.get("business") or {}
            subscription_active = await repository.is_business_subscription_active(
                payload.business_id or ""
            )
            valid_role = valid_membership_role(membership, role, payload.branch_id)
            inactive_owner = role == "owner" and membership.get("role_key") == "owner"
            if (
                normalized_label(business.get("status", "")) != "active"
                or (not subscription_active and not inactive_owner)
                or (subscription_active and not valid_role)
                or (role in ("owner", "manager") and claims.get("aal") != "aal2")
            ):
                raise AuthenticationError("Please sign in again.")
    except (AuthenticationError, RecordNotFound) as exc:
        log_auth_diagnostic(
            "session_refresh_validation",
            "failure",
            401,
            "expired_or_invalid_session",
        )
        raise PlatformError(401, "AUTH_SESSION_EXPIRED", "Please sign in again.") from exc
    except RepositoryError as exc:
        if exc.status_code == 401:
            log_auth_diagnostic(
                "session_refresh_validation",
                "failure",
                401,
                "unauthenticated",
            )
            raise PlatformError(
                401, "AUTH_SESSION_EXPIRED", "Please sign in again."
            ) from exc
        if exc.status_code == 403:
            log_auth_diagnostic(
                "session_refresh_validation",
                "failure",
                403,
                "permission_denied",
            )
            raise PlatformError(
                403,
                "SESSION_ACCESS_DENIED",
                "Session access is not available.",
            ) from exc
        log_auth_diagnostic(
            "session_refresh_validation",
            "failure",
            503,
            "upstream_unavailable",
        )
        raise PlatformError(
            503,
            "SESSION_REFRESH_UNAVAILABLE",
            "Session refresh is temporarily unavailable.",
        ) from exc
    except httpx.HTTPError as exc:
        log_auth_diagnostic(
            "session_refresh_validation",
            "failure",
            503,
            "upstream_unavailable",
        )
        raise PlatformError(
            503,
            "SESSION_REFRESH_UNAVAILABLE",
            "Session refresh is temporarily unavailable.",
        ) from exc

    await record_auth_event(
        request,
        user_id,
        client_ip,
        "SUCCESS",
        "authentication.session_refreshed",
        actor_id=user_id,
        business_id=payload.business_id,
    )
    log_auth_diagnostic("session_refresh", "success", 200)
    session.update({
        "portal": payload.portal,
        "position": payload.position,
        "business_id": payload.business_id,
        "branch_id": payload.branch_id if subscription_active else None,
        "destination": (
            admin.get("destination") or "/admin/overview"
            if payload.portal == "administrator"
            else (
                "/business/billing"
                if not subscription_active
                else {
                    "owner": "/business/overview",
                    "manager": "/business/operations",
                    "staff": "/business/overview",
                }.get(normalized_label(payload.position), "/business/overview")
            )
        ),
        "must_change_password": bool(profile.get("must_change_password")),
    })
    return session


@app.post("/api/v1/auth/reset-password")
async def auth_reset_password(
    payload: PasswordResetRequest,
    request: Request,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Password update is not configured.")
    client_ip = request_ip(request)
    token = authorization.removeprefix("Bearer ").strip()
    try:
        claims = await supabase_auth.verify_access_token(token, client_ip)
        repository = platform_repository(authorization)
        profile = await repository.get_profile()
        if str(claims.get("sub")) != user_id:
            raise PlatformError(401, "UNAUTHENTICATED", "Please sign in again.")
        if profile.get("disabled"):
            raise PlatformError(
                403,
                "ACCOUNT_SUSPENDED",
                "Your access is suspended. Contact your manager.",
            )
        if (
            claims.get("aal") != "aal2"
            and not profile.get("must_change_password")
            and not email_otp_verified(claims)
        ):
            admin = await repository.get_platform_admin(user_id)
            if not admin or not admin.get("is_active"):
                raise PlatformError(403, "MFA_REQUIRED", "Verify with your authenticator first.")
        await supabase_auth.update_password(token, payload.password, client_ip)
        await system_repository().complete_password_change(user_id)
    except PlatformError:
        raise
    except (AuthenticationError, RepositoryError, httpx.HTTPError) as exc:
        raise PlatformError(
            503, "PASSWORD_UPDATE_FAILED", "The password could not be updated."
        ) from exc
    await record_auth_event(
        request,
        user_id,
        client_ip,
        "SUCCESS",
        "authentication.password_changed",
        actor_id=user_id,
    )
    return {"status": "password_updated"}


@app.get("/api/v1/admin/bootstrap/status")
async def admin_bootstrap_status():
    if not settings.supabase_server_configured:
        raise PlatformError(
            503,
            "SUPABASE_NOT_CONFIGURED",
            "Administrator account setup is unavailable.",
        )
    try:
        status = await system_repository().get_platform_admin_bootstrap_status()
    except (RepositoryError, httpx.HTTPError) as exc:
        raise PlatformError(
            503,
            "ADMIN_BOOTSTRAP_UNAVAILABLE",
            "Administrator account setup is unavailable.",
        ) from exc
    status["registration_enabled"] = len(
        settings.platform_admin_bootstrap_secret
    ) >= 32
    return status


@app.post("/api/v1/admin/bootstrap", status_code=201)
async def admin_bootstrap(payload: AdminBootstrapRequest, request: Request):
    if (
        not settings.supabase_server_configured
        or len(settings.platform_admin_bootstrap_secret) < 32
    ):
        raise PlatformError(
            503,
            "ADMIN_BOOTSTRAP_UNAVAILABLE",
            "Administrator account setup is unavailable.",
        )

    client_ip = request_ip(request)
    if await check_signin_rate_limit(request, payload.email, client_ip):
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "REFUSED",
            "authentication.admin_bootstrap_rate_limited",
            metadata={"position": payload.position},
        )
        raise PlatformError(
            429,
            "ADMIN_BOOTSTRAP_RATE_LIMITED",
            "Too many setup attempts. Wait before trying again.",
        )

    if not hmac.compare_digest(
        payload.bootstrap_key,
        settings.platform_admin_bootstrap_secret,
    ):
        log_auth_diagnostic(
            "admin_bootstrap_secret_validation",
            "failure",
            401,
            "invalid_bootstrap_secret",
        )
        await reject_login(
            request,
            payload.email,
            client_ip,
            "authentication.admin_bootstrap_failed",
            metadata={"position": payload.position},
        )
        raise PlatformError(401, "AUTH_INVALID", "Those details don’t match.")

    log_auth_diagnostic("admin_bootstrap_secret_validation", "success", 200)
    repository = system_repository()
    try:
        bootstrap = await repository.get_platform_admin_bootstrap_status()
    except (RepositoryError, httpx.HTTPError) as exc:
        raise PlatformError(
            503,
            "ADMIN_BOOTSTRAP_UNAVAILABLE",
            "Administrator account setup is unavailable.",
        ) from exc

    available_positions = bootstrap.get("available_positions")
    if not isinstance(available_positions, list) or not all(
        isinstance(position, str) for position in available_positions
    ):
        raise PlatformError(
            503,
            "ADMIN_BOOTSTRAP_UNAVAILABLE",
            "Administrator account setup is unavailable.",
        )
    if (
        bootstrap.get("state") != "OPEN"
        or payload.position not in available_positions
    ):
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "REFUSED",
            "authentication.admin_bootstrap_unavailable",
            metadata={"position": payload.position},
        )
        if bootstrap.get("state") != "OPEN":
            raise PlatformError(
                410,
                "ADMIN_BOOTSTRAP_LOCKED",
                "The administrator account setup window is closed.",
            )
        raise PlatformError(
            409,
            "ADMIN_POSITION_FILLED",
            "That administrator position has already been assigned.",
        )

    try:
        user_id = await supabase_auth.create_user(
            payload.email,
            payload.password,
            payload.display_name,
        )
    except (AuthenticationError, httpx.HTTPError) as exc:
        log_auth_diagnostic(
            "admin_auth_identity_creation",
            "failure",
            401,
            "account_creation_failed",
        )
        await reject_login(
            request,
            payload.email,
            client_ip,
            "authentication.admin_bootstrap_failed",
            metadata={"position": payload.position},
        )
        raise PlatformError(
            401,
            "ADMIN_BOOTSTRAP_FAILED",
            "The account could not be created. Check the details and try again.",
        ) from exc

    log_auth_diagnostic("admin_auth_identity_creation", "success", 201)

    async def rollback_auth_user() -> None:
        try:
            await supabase_auth.delete_user(user_id)
        except (AuthenticationError, httpx.HTTPError) as exc:
            logger.exception(
                "Unable to roll back unassigned administrator Auth user",
            )
            raise PlatformError(
                503,
                "ADMIN_BOOTSTRAP_ROLLBACK_FAILED",
                "Account setup needs administrator support before it can be retried.",
            ) from exc

    try:
        result = await repository.register_platform_admin({
            "p_user_id": user_id,
            "p_email": payload.email,
            "p_display_name": payload.display_name,
            "p_username": payload.username,
            "p_position": payload.position,
            "p_source_ip": client_ip,
            "p_device": request.headers.get("user-agent", "")[:500],
            "p_account_hash": account_hash(payload.email),
            "p_ip_hash": address_hash(client_ip),
        })
    except (RepositoryError, httpx.HTTPError) as exc:
        log_auth_diagnostic(
            "admin_database_registration",
            "failure",
            503,
            "database_unavailable",
        )
        await rollback_auth_user()
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "REFUSED",
            "authentication.admin_bootstrap_failed",
            actor_id=user_id,
            metadata={"position": payload.position, "reason": "database_unavailable"},
        )
        raise PlatformError(
            503,
            "ADMIN_BOOTSTRAP_UNAVAILABLE",
            "Administrator account setup could not be completed.",
        ) from exc

    if (
        result.get("ok") is not True
        or result.get("user_id") != user_id
        or result.get("position") != payload.position
    ):
        log_auth_diagnostic(
            "admin_database_registration",
            "failure",
            409,
            "registration_rejected",
        )
        await rollback_auth_user()
        code = result.get("code")
        await record_auth_event(
            request,
            payload.email,
            client_ip,
            "REFUSED",
            "authentication.admin_bootstrap_unavailable",
            actor_id=user_id,
            metadata={"position": payload.position, "reason": code or "invalid_result"},
        )
        if code == "BOOTSTRAP_LOCKED":
            raise PlatformError(
                410,
                "ADMIN_BOOTSTRAP_LOCKED",
                "The administrator account setup window is closed.",
            )
        if code == "POSITION_FILLED":
            raise PlatformError(
                409,
                "ADMIN_POSITION_FILLED",
                "That administrator position has already been assigned.",
            )
        if code == "USERNAME_TAKEN":
            raise PlatformError(
                409,
                "ADMIN_USERNAME_TAKEN",
                "That username is unavailable. Choose another.",
            )
        if code == "USERNAME_INVALID":
            raise PlatformError(
                422,
                "ADMIN_USERNAME_INVALID",
                "Enter a valid username.",
            )
        raise PlatformError(
            409,
            "ADMIN_BOOTSTRAP_REJECTED",
            "The administrator account could not be assigned to that position.",
        )

    log_auth_diagnostic("admin_database_registration", "success", 201)
    return {
        "status": "created",
        "nynsa_id": result["nynsa_id"],
        "position": payload.position,
        "revenue_share_bps": result["revenue_share_bps"],
    }


def administrator_repository_error(
    error: RepositoryError,
    denied_code: str,
    unavailable_code: str,
    message: str,
) -> PlatformError:
    if error.status_code == 401:
        return PlatformError(401, "UNAUTHENTICATED", "Please sign in again.")
    if error.status_code == 403:
        return PlatformError(403, denied_code, message)
    return PlatformError(503, unavailable_code, message)


async def require_platform_admin(
    repository: SupabasePlatformRepository,
    user_id: str,
    allowed_positions: set[str] | frozenset[str] | None = None,
) -> str:
    admin = await repository.get_platform_admin(user_id)
    position = admin.get("position") if admin else None
    if (
        not admin
        or not admin.get("is_active")
        or position not in ADMIN_POSITIONS
        or not await repository.is_platform_position(position)
    ):
        raise PlatformError(
            403,
            "ADMIN_ACCESS_DENIED",
            "Administrator access is not available for this session.",
        )
    if allowed_positions is not None and position not in allowed_positions:
        raise PlatformError(
            403,
            "ADMIN_ACCESS_DENIED",
            "This operation is not available for your administrator position.",
        )
    return position


@app.get("/api/v1/admin/dashboard")
async def admin_dashboard(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if not settings.supabase_server_configured:
        raise PlatformError(
            503,
            "SUPABASE_NOT_CONFIGURED",
            "Administrator dashboard is unavailable.",
        )
    try:
        return await platform_repository(authorization).get_platform_admin_dashboard()
    except RepositoryError as exc:
        if exc.status_code == 401:
            raise PlatformError(
                401, "UNAUTHENTICATED", "Please sign in again."
            ) from exc
        if exc.status_code == 429 or (exc.status_code or 0) >= 500:
            raise PlatformError(
                503,
                "ADMIN_DASHBOARD_UNAVAILABLE",
                "Administrator dashboard is unavailable.",
            ) from exc
        raise PlatformError(
            403,
            "ADMIN_DASHBOARD_DENIED",
            "Administrator dashboard access is not available for this session.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503,
            "ADMIN_DASHBOARD_UNAVAILABLE",
            "Administrator dashboard is unavailable.",
        ) from exc


@app.patch("/api/v1/admin/profile")
async def update_admin_profile(
    payload: AdminProfileUpdateRequest,
    request: Request,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Account settings are unavailable.")
    client_ip = request_ip(request)
    try:
        result = await platform_repository(authorization).update_platform_admin_profile(
            payload.model_dump()
        )
    except RepositoryError as exc:
        raise PlatformError(
            403, "ADMIN_PROFILE_UPDATE_DENIED", "Administrator profile could not be updated."
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_PROFILE_UPDATE_UNAVAILABLE", "Account settings are unavailable."
        ) from exc

    if result.get("ok") is not True:
        code = result.get("code")
        if code == "USERNAME_TAKEN":
            raise PlatformError(409, "ADMIN_USERNAME_TAKEN", "That username is already in use.")
        if code == "USERNAME_INVALID":
            raise PlatformError(422, "ADMIN_USERNAME_INVALID", "Enter a valid username.")
        if code == "DISPLAY_NAME_INVALID":
            raise PlatformError(422, "ADMIN_DISPLAY_NAME_INVALID", "Enter a valid display name.")
        raise PlatformError(403, "ADMIN_PROFILE_UPDATE_DENIED", "Administrator profile could not be updated.")

    await record_auth_event(
        request,
        user_id,
        client_ip,
        "SUCCESS",
        "authentication.admin_profile_updated",
        actor_id=user_id,
        metadata={"fields": ["display_name", "username"]},
    )
    return {
        "display_name": result["display_name"],
        "username": result["username"],
    }


@app.post("/api/v1/admin/recovery-email")
async def request_admin_recovery_email_change(
    payload: AdminRecoveryEmailRequest,
    request: Request,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Account settings are unavailable.")
    if not authorization.startswith("Bearer "):
        raise PlatformError(401, "UNAUTHENTICATED", "Please sign in again.")

    client_ip = request_ip(request)
    token = authorization.removeprefix("Bearer ").strip()
    try:
        claims = await supabase_auth.verify_access_token(token, client_ip)
        if str(claims.get("sub")) != user_id:
            raise PlatformError(401, "UNAUTHENTICATED", "Please sign in again.")

        repository = platform_repository(authorization)
        profile = await active_account_profile(repository)
        admin = await repository.get_platform_admin(user_id)
        if (
            not profile
            or profile.get("must_change_password")
            or not admin
            or not admin.get("is_active")
        ):
            raise PlatformError(
                403, "ADMIN_PROFILE_UPDATE_DENIED", "Administrator profile could not be updated."
            )

        await supabase_auth.update_email(token, payload.email, client_ip)
    except PlatformError:
        raise
    except AuthenticationError as exc:
        raise PlatformError(
            502,
            "ADMIN_RECOVERY_EMAIL_UPDATE_FAILED",
            "Supabase could not start recovery email verification. Try again later.",
        ) from exc
    except (RepositoryError, httpx.HTTPError) as exc:
        raise PlatformError(
            503, "ADMIN_PROFILE_UPDATE_UNAVAILABLE", "Account settings are unavailable."
        ) from exc

    await record_auth_event(
        request,
        user_id,
        client_ip,
        "SUCCESS",
        "authentication.admin_recovery_email_change_requested",
        actor_id=user_id,
    )
    return {
        "status": "verification_required",
        "message": "Confirm the email change using the verification instructions from Supabase.",
    }


@app.get("/api/v1/admin/announcements")
async def list_admin_announcements(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if not settings.supabase_server_configured:
        raise PlatformError(
            503,
            "SUPABASE_NOT_CONFIGURED",
            "Announcements are unavailable.",
        )
    repository = platform_repository(authorization)
    try:
        if not await repository.is_platform_position(
            "Head of Marketing & Communications"
        ):
            raise PlatformError(
                403,
                "ADMIN_ANNOUNCEMENTS_DENIED",
                "Announcements are only available to Marketing and Communications.",
            )
        return {"announcements": await repository.list_platform_announcements()}
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_ANNOUNCEMENTS_DENIED",
            "ADMIN_ANNOUNCEMENTS_UNAVAILABLE",
            "Announcements are not available for this session.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503,
            "ADMIN_ANNOUNCEMENTS_UNAVAILABLE",
            "Announcements are unavailable.",
        ) from exc


@app.post("/api/v1/admin/announcements", status_code=201)
async def create_admin_announcement(
    payload: AdminAnnouncementRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if not settings.supabase_server_configured:
        raise PlatformError(
            503,
            "SUPABASE_NOT_CONFIGURED",
            "Announcements are unavailable.",
        )
    repository = platform_repository(authorization)
    try:
        if not await repository.is_platform_position(
            "Head of Marketing & Communications"
        ):
            raise PlatformError(
                403,
                "ADMIN_ANNOUNCEMENTS_DENIED",
                "Announcements are only available to Marketing and Communications.",
            )
        return await repository.create_platform_announcement(
            user_id,
            payload.title.strip(),
            payload.body.strip(),
        )
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_ANNOUNCEMENTS_DENIED",
            "ADMIN_ANNOUNCEMENTS_UNAVAILABLE",
            "Announcements are not available for this session.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503,
            "ADMIN_ANNOUNCEMENTS_UNAVAILABLE",
            "Announcements are unavailable.",
        ) from exc


@app.get("/api/v1/admin/audit")
async def list_admin_audit(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(repository, user_id)
        return {"events": await repository.list_platform_admin_audit()}
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_AUDIT_DENIED",
            "ADMIN_AUDIT_UNAVAILABLE",
            "Administrator activity is unavailable.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_AUDIT_UNAVAILABLE", "Administrator activity is unavailable."
        ) from exc


@app.get("/api/v1/admin/work-items")
async def list_admin_work_items(
    department: AdminDepartment | None = None,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(repository, user_id)
        return {
            "items": await repository.list_platform_admin_work_items(department),
        }
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_WORK_ITEMS_DENIED",
            "ADMIN_WORK_ITEMS_UNAVAILABLE",
            "Work items are unavailable.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_WORK_ITEMS_UNAVAILABLE", "Work items are unavailable."
        ) from exc


@app.post("/api/v1/admin/work-items", status_code=201)
async def create_admin_work_item(
    payload: AdminWorkItemRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        position = await require_platform_admin(repository, user_id)
        if position != ADMIN_DEPARTMENT_POSITIONS[payload.department]:
            raise PlatformError(
                403,
                "ADMIN_WORK_ITEM_WRITE_DENIED",
                "Only the responsible department administrator can create this record.",
            )
        item = await repository.create_platform_admin_work_item(
            payload.model_dump(mode="json")
        )
        return {"item": item}
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_WORK_ITEM_WRITE_DENIED",
            "ADMIN_WORK_ITEMS_UNAVAILABLE",
            "The work item could not be saved.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_WORK_ITEMS_UNAVAILABLE", "The work item could not be saved."
        ) from exc


@app.patch("/api/v1/admin/work-items/{item_id}")
async def update_admin_work_item(
    item_id: UUID,
    payload: AdminWorkItemRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        position = await require_platform_admin(repository, user_id)
        if position != ADMIN_DEPARTMENT_POSITIONS[payload.department]:
            raise PlatformError(
                403,
                "ADMIN_WORK_ITEM_WRITE_DENIED",
                "Only the responsible department administrator can update this record.",
            )
        item = await repository.update_platform_admin_work_item(
            str(item_id),
            payload.model_dump(mode="json"),
        )
        return {"item": item}
    except PlatformError:
        raise
    except RecordNotFound as exc:
        raise PlatformError(404, "ADMIN_WORK_ITEM_NOT_FOUND", "Work item not found.") from exc
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_WORK_ITEM_WRITE_DENIED",
            "ADMIN_WORK_ITEMS_UNAVAILABLE",
            "The work item could not be updated.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_WORK_ITEMS_UNAVAILABLE", "The work item could not be updated."
        ) from exc


@app.get("/api/v1/admin/campaign-metrics")
async def list_admin_campaign_metrics(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(repository, user_id)
        return {
            "metrics": await repository.list_platform_admin_campaign_metrics(),
        }
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_CAMPAIGN_METRICS_DENIED",
            "ADMIN_CAMPAIGN_METRICS_UNAVAILABLE",
            "Campaign metrics are unavailable.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_CAMPAIGN_METRICS_UNAVAILABLE", "Campaign metrics are unavailable."
        ) from exc


@app.post("/api/v1/admin/campaign-metrics", status_code=201)
async def create_admin_campaign_metric(
    payload: AdminCampaignMetricRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(
            repository,
            user_id,
            {"Head of Marketing & Communications"},
        )
        metric = await repository.create_platform_admin_campaign_metric(
            payload.model_dump(mode="json")
        )
        return {"metric": metric}
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_CAMPAIGN_METRICS_DENIED",
            "ADMIN_CAMPAIGN_METRICS_UNAVAILABLE",
            "The campaign metric could not be saved.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_CAMPAIGN_METRICS_UNAVAILABLE", "The campaign metric could not be saved."
        ) from exc


@app.patch("/api/v1/admin/campaign-metrics/{metric_id}")
async def update_admin_campaign_metric(
    metric_id: UUID,
    payload: AdminCampaignMetricRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(
            repository,
            user_id,
            {"Head of Marketing & Communications"},
        )
        metric = await repository.update_platform_admin_campaign_metric(
            str(metric_id),
            payload.model_dump(mode="json"),
        )
        return {"metric": metric}
    except PlatformError:
        raise
    except RecordNotFound as exc:
        raise PlatformError(404, "ADMIN_CAMPAIGN_METRIC_NOT_FOUND", "Campaign metric not found.") from exc
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_CAMPAIGN_METRICS_DENIED",
            "ADMIN_CAMPAIGN_METRICS_UNAVAILABLE",
            "The campaign metric could not be updated.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_CAMPAIGN_METRICS_UNAVAILABLE", "The campaign metric could not be updated."
        ) from exc


@app.get("/api/v1/admin/financial-records")
async def list_admin_financial_records(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(repository, user_id, {"CEO", "CFO"})
        return {
            "records": await repository.list_platform_admin_financial_records(),
        }
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_FINANCIAL_RECORDS_DENIED",
            "ADMIN_FINANCIAL_RECORDS_UNAVAILABLE",
            "Financial records are unavailable.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_FINANCIAL_RECORDS_UNAVAILABLE", "Financial records are unavailable."
        ) from exc


@app.post("/api/v1/admin/financial-records", status_code=201)
async def create_admin_financial_record(
    payload: AdminFinancialRecordRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(repository, user_id, {"CFO"})
        record = await repository.create_platform_admin_financial_record(
            payload.model_dump(mode="json")
        )
        return {"record": record}
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_FINANCIAL_RECORDS_DENIED",
            "ADMIN_FINANCIAL_RECORDS_UNAVAILABLE",
            "The financial record could not be saved.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_FINANCIAL_RECORDS_UNAVAILABLE", "The financial record could not be saved."
        ) from exc


@app.patch("/api/v1/admin/financial-records/{record_id}")
async def update_admin_financial_record(
    record_id: UUID,
    payload: AdminFinancialRecordRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(repository, user_id, {"CFO"})
        record = await repository.update_platform_admin_financial_record(
            str(record_id),
            payload.model_dump(mode="json"),
        )
        return {"record": record}
    except PlatformError:
        raise
    except RecordNotFound as exc:
        raise PlatformError(404, "ADMIN_FINANCIAL_RECORD_NOT_FOUND", "Financial record not found.") from exc
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_FINANCIAL_RECORDS_DENIED",
            "ADMIN_FINANCIAL_RECORDS_UNAVAILABLE",
            "The financial record could not be updated.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_FINANCIAL_RECORDS_UNAVAILABLE", "The financial record could not be updated."
        ) from exc


@app.get("/api/v1/admin/notifications")
async def list_admin_notifications(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(repository, user_id)
        return {
            "notifications": await repository.list_platform_admin_notifications(),
        }
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_NOTIFICATIONS_DENIED",
            "ADMIN_NOTIFICATIONS_UNAVAILABLE",
            "Notifications are unavailable.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_NOTIFICATIONS_UNAVAILABLE", "Notifications are unavailable."
        ) from exc


@app.post("/api/v1/admin/notifications", status_code=201)
async def create_admin_notification(
    payload: AdminNotificationCreateRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(repository, user_id, {"CEO"})
        notification = await repository.create_platform_admin_notification(
            payload.model_dump(mode="json")
        )
        return {"notification": notification}
    except PlatformError:
        raise
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_NOTIFICATIONS_DENIED",
            "ADMIN_NOTIFICATIONS_UNAVAILABLE",
            "The notification could not be saved.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_NOTIFICATIONS_UNAVAILABLE", "The notification could not be saved."
        ) from exc


@app.patch("/api/v1/admin/notifications/{notification_id}")
async def update_admin_notification(
    notification_id: UUID,
    payload: AdminNotificationUpdateRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    repository = platform_repository(authorization)
    try:
        await require_platform_admin(repository, user_id, {"CEO"})
        notification = await repository.update_platform_admin_notification(
            str(notification_id),
            payload.model_dump(mode="json", exclude_unset=True),
        )
        return {"notification": notification}
    except PlatformError:
        raise
    except RecordNotFound as exc:
        raise PlatformError(404, "ADMIN_NOTIFICATION_NOT_FOUND", "Notification not found.") from exc
    except RepositoryError as exc:
        raise administrator_repository_error(
            exc,
            "ADMIN_NOTIFICATIONS_DENIED",
            "ADMIN_NOTIFICATIONS_UNAVAILABLE",
            "The notification could not be updated.",
        ) from exc
    except httpx.HTTPError as exc:
        raise PlatformError(
            503, "ADMIN_NOTIFICATIONS_UNAVAILABLE", "The notification could not be updated."
        ) from exc


@app.post("/api/v1/auth/admin/login")
async def admin_login(payload: AdminLoginRequest, request: Request):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Administrator sign-in is not configured.")
    client_ip = request_ip(request)
    nynsa_id = payload.nynsa_id
    if await check_signin_rate_limit(request, nynsa_id, client_ip):
        await record_auth_event(
            request, nynsa_id, client_ip, "REFUSED", "authentication.admin_sign_in_rate_limited"
        )
        raise PlatformError(401, "AUTH_INVALID", "Those details don’t match.")

    verification_phase = "resolve_admin_id"
    try:
        email = await system_repository().resolve_platform_admin_email(nynsa_id)
        if not email:
            log_auth_diagnostic(
                "admin_id_resolution",
                "failure",
                401,
                "administrator_not_found",
            )
            await reject_login(
                request,
                nynsa_id,
                client_ip,
                "authentication.admin_sign_in_failed",
            )
        log_auth_diagnostic("admin_id_resolution", "success", 200)
        if await check_signin_rate_limit(request, email, client_ip):
            await record_auth_event(
                request,
                nynsa_id,
                client_ip,
                "REFUSED",
                "authentication.admin_sign_in_rate_limited",
            )
            raise PlatformError(401, "AUTH_INVALID", "Those details don’t match.")

        verification_phase = "password_sign_in"
        session = await supabase_auth.sign_in_with_password(email, payload.password, client_ip)
        log_auth_diagnostic("admin_password_authentication", "success", 200)
        verification_phase = "verify_access_token"
        claims = await supabase_auth.verify_access_token(session["access_token"], client_ip)
        log_auth_diagnostic("admin_access_token_verification", "success", 200)
        subject = str(claims["sub"])
        repository = platform_repository(f"Bearer {session['access_token']}")
        verification_phase = "record_session_activity"
        if not await repository.is_active_session(str(claims["session_id"]), subject):
            log_auth_diagnostic(
                "admin_active_session_check",
                "failure",
                401,
                "inactive_session",
            )
            await sign_out_unreleased_session(session, client_ip)
            return await reject_login(
                request, nynsa_id, client_ip, "authentication.admin_sign_in_failed", actor_id=subject
            )
        log_auth_diagnostic("admin_active_session_check", "success", 200)
        verification_phase = "read_profile"
        profile = await active_account_profile(repository)
        log_auth_diagnostic(
            "admin_account_status_check",
            "success" if profile else "failure",
            200 if profile else 401,
            "none" if profile else "inactive_account",
        )
        verification_phase = "read_admin"
        admin = await repository.get_platform_admin(subject)
        if not profile or not admin or not admin.get("is_active"):
            log_auth_diagnostic(
                "admin_role_authorization",
                "failure",
                401,
                "inactive_or_unassigned_role",
            )
            await sign_out_unreleased_session(session, client_ip)
            return await reject_login(
                request, nynsa_id, client_ip, "authentication.admin_sign_in_failed", actor_id=subject
            )
        log_auth_diagnostic("admin_role_authorization", "success", 200)
    except AuthenticationError as exc:
        log_auth_diagnostic(
            verification_phase,
            "failure",
            401,
            "authentication_failed",
        )
        logger.warning(
            "Administrator login authentication check failed "
            "(phase=%s, error_type=%s)",
            verification_phase,
            type(exc).__name__,
        )
        await sign_out_unreleased_session(locals().get("session", {}), client_ip)
        await reject_login(request, nynsa_id, client_ip, "authentication.admin_sign_in_failed")
    except (RepositoryError, httpx.HTTPError) as exc:
        status_code = getattr(exc, "status_code", None)
        if status_code is None:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
        log_auth_diagnostic(
            verification_phase,
            "failure",
            503,
            "authorization_unavailable",
        )
        logger.error(
            "Administrator login verification failed "
            "(phase=%s, error_type=%s, upstream_status=%s)",
            verification_phase,
            type(exc).__name__,
            status_code,
        )
        await sign_out_unreleased_session(locals().get("session", {}), client_ip)
        raise PlatformError(
            503, "AUTHORIZATION_UNAVAILABLE", "Administrator access could not be verified."
        ) from exc

    try:
        await record_auth_event(
            request,
            nynsa_id,
            client_ip,
            "SUCCESS",
            "authentication.admin_sign_in",
            actor_id=subject,
            metadata={"position": admin["position"]},
        )
    except PlatformError:
        await sign_out_unreleased_session(session, client_ip)
        raise
    log_auth_diagnostic("admin_session_issued", "success", 200)
    return {
        "access_token": session["access_token"],
        "refresh_token": session.get("refresh_token"),
        "destination": admin.get("destination") or "/admin/overview",
        "position": admin["position"],
        "portal": "administrator",
        "must_change_password": bool(profile.get("must_change_password")),
    }


@app.post("/api/v1/auth/business/login")
async def business_login(payload: BusinessLoginRequest, request: Request):
    if not settings.supabase_server_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Business sign-in is not configured.")
    client_ip = request_ip(request)
    login_id = " ".join(payload.login_id.strip().split())
    if await check_signin_rate_limit(request, login_id, client_ip):
        await record_auth_event(
            request,
            login_id,
            client_ip,
            "REFUSED",
            "authentication.business_sign_in_rate_limited",
        )
        raise PlatformError(401, "AUTH_INVALID", "Those details don’t match.")

    staff_id = None if "@" in login_id else login_id
    email = login_id.lower() if staff_id is None else None
    try:
        if email is None:
            email = await system_repository().resolve_staff_email(
                payload.business_id,
                login_id,
            )
        if not email:
            return await reject_login(
                request,
                login_id,
                client_ip,
                "authentication.business_sign_in_failed",
                business_id=None,
            )

        email = email.strip().lower()
        if await check_signin_rate_limit(request, email, client_ip):
            await record_auth_event(
                request,
                email,
                client_ip,
                "REFUSED",
                "authentication.business_sign_in_rate_limited",
            )
            raise PlatformError(401, "AUTH_INVALID", "Those details don’t match.")

        session = await supabase_auth.sign_in_with_password(
            email,
            payload.password,
            client_ip,
        )
        claims = await supabase_auth.verify_access_token(session["access_token"], client_ip)
        subject = str(claims["sub"])
        repository = platform_repository(f"Bearer {session['access_token']}")
        if not await repository.is_active_session(str(claims["session_id"]), subject):
            await sign_out_unreleased_session(session, client_ip)
            return await reject_login(
                request,
                email,
                client_ip,
                "authentication.business_sign_in_failed",
                actor_id=subject,
            )
        profile = await active_account_profile(repository)
        memberships = await repository.list_memberships()
        match = matching_business_membership(
            memberships,
            payload.business_id,
            payload.business_name,
            payload.position,
            staff_id,
        )
        if not profile or not match:
            await sign_out_unreleased_session(session, client_ip)
            return await reject_login(
                request,
                email,
                client_ip,
                "authentication.business_sign_in_failed",
                actor_id=subject,
            )

        business, membership, branches = match
        verified_session = await complete_mfa_if_required(
            session,
            payload.mfa_code,
            client_ip,
            required=payload.position in ("owner", "manager"),
            claims=claims,
        )
        if verified_session is None:
            await record_auth_event(
                request,
                email,
                client_ip,
                "REFUSED",
                "authentication.business_mfa_required",
                actor_id=subject,
                business_id=business["id"],
            )
            return {"mfa_required": True}

        verified_repository = platform_repository(
            f"Bearer {verified_session['access_token']}"
        )
        verified_profile = await active_account_profile(verified_repository)
        verified_memberships = await verified_repository.list_memberships()
        verified_match = matching_business_membership(
            verified_memberships,
            payload.business_id,
            payload.business_name,
            payload.position,
            staff_id,
        )
        if not verified_profile or not verified_match:
            await sign_out_unreleased_session(verified_session, client_ip)
            return await reject_login(
                request,
                email,
                client_ip,
                "authentication.business_sign_in_failed",
                actor_id=subject,
                business_id=business["id"],
            )
        business, membership, branches = verified_match
        subscription_active = await verified_repository.is_business_subscription_active(
            business["id"]
        )
        if not subscription_active and payload.position != "owner":
            await sign_out_unreleased_session(verified_session, client_ip)
            return await reject_login(
                request,
                email,
                client_ip,
                "authentication.business_sign_in_failed",
                actor_id=subject,
                business_id=business["id"],
            )
    except MfaEnrollmentRequired as exc:
        branch_id = branches[0]["id"] if len(branches) == 1 else None
        try:
            await record_auth_event(
                request,
                email,
                client_ip,
                "REFUSED",
                "authentication.business_mfa_enrollment_required",
                actor_id=subject,
                business_id=business["id"],
                branch_id=branch_id,
                metadata={"role": payload.position},
            )
        except PlatformError:
            await sign_out_unreleased_session(exc.session, client_ip)
            raise
        return {
            "mfa_enrollment_required": True,
            "setup_token": exc.session["access_token"],
            "portal": "business",
            "position": payload.position,
            "business_id": business["id"],
            "branch_id": branch_id,
        }
    except PlatformError:
        raise
    except AuthenticationError:
        await sign_out_unreleased_session(locals().get("session", {}), client_ip)
        await reject_login(
            request,
            email or login_id,
            client_ip,
            "authentication.business_sign_in_failed",
        )
    except (RepositoryError, httpx.HTTPError) as exc:
        await sign_out_unreleased_session(locals().get("session", {}), client_ip)
        raise PlatformError(
            503, "AUTHORIZATION_UNAVAILABLE", "Business access could not be verified."
        ) from exc

    branch_id = branches[0]["id"] if subscription_active and len(branches) == 1 else None
    destination = (
        "/business/overview"
        if subscription_active
        else "/business/billing"
    )
    try:
        await record_auth_event(
            request,
            email,
            client_ip,
            "SUCCESS",
            "authentication.business_sign_in",
            actor_id=subject,
            business_id=business["id"],
            branch_id=branch_id,
            metadata={"role": payload.position, "mfa": payload.position in ("owner", "manager")},
        )
    except PlatformError:
        await sign_out_unreleased_session(verified_session, client_ip)
        raise
    return {
        "access_token": verified_session["access_token"],
        "refresh_token": verified_session.get("refresh_token"),
        "business_id": business["id"],
        "branch_id": branch_id,
        "destination": destination,
        "role": payload.position,
        "position": payload.position,
        "portal": "business",
        "must_change_password": bool(verified_profile.get("must_change_password")),
    }


@app.post("/api/v1/users/register", status_code=201)
def register(payload: RegisterRequest):
    if settings.app_env != "development":
        raise PlatformError(
            403,
            "INVITATION_REQUIRED",
            "Accounts can only be created through the approved invitation workflow.",
        )
    try:
        user = store.create_user(payload.email, payload.display_name)
        if settings.app_env == "development":
            token = f"dev-{user['id']}"
            user["development_token"] = token
        return user
    except ValueError as exc:
        raise PlatformError(409, "USER_EXISTS", str(exc)) from exc


@app.get("/api/v1/workspaces")
async def workspaces(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        memberships = await repo.list_memberships()
        workspaces = []
        for membership in memberships:
            business = membership.get("business") or {}
            if membership.get("role_key") == "owner":
                branches = [
                    branch for branch in business.get("branches", [])
                    if normalized_label(branch.get("status", "")) == "active"
                ]
            else:
                branches = [
                    assignment["branch"]
                    for assignment in membership.get("branch_assignments", [])
                    if normalized_label(assignment.get("status", "")) == "active"
                    and normalized_label((assignment.get("branch") or {}).get("status", "")) == "active"
                ]
            membership_view = {**membership, "branches": branches}
            workspaces.append({"business": business, "membership": membership_view})
        return {
            "workspaces": workspaces
        }
    memberships = store.memberships_for(user_id)
    return {
        "workspaces": [
            {
                "business": store.businesses.get(membership["business_id"]),
                "membership": membership,
            }
            for membership in memberships
        ]
    }


@app.get("/api/v1/account")
async def account(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        try:
            profile = await repo.get_profile()
        except RecordNotFound as exc:
            raise PlatformError(404, "PROFILE_NOT_FOUND", "Profile not found") from exc
        except RepositoryError as exc:
            if exc.status_code == 401:
                raise PlatformError(
                    401, "UNAUTHENTICATED", "Please sign in again."
                ) from exc
            if exc.status_code == 403:
                raise PlatformError(
                    403, "PROFILE_ACCESS_DENIED", "Profile access is not available."
                ) from exc
            raise PlatformError(
                503, "PROFILE_UNAVAILABLE", "Profile could not be loaded."
            ) from exc
        except httpx.HTTPError as exc:
            raise PlatformError(
                503, "PROFILE_UNAVAILABLE", "Profile could not be loaded."
            ) from exc
        return profile
    user = store.users[user_id]
    return {
        "id": user["id"],
        "email": user["email"],
        "display_name": user["display_name"],
        "email_verified": user["email_verified"],
    }


async def resolve_business_context(
    x_business_id: str = Header(default="", alias="X-Business-ID"),
    x_branch_id: str = Header(default="", alias="X-Branch-ID"),
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
) -> dict:
    if not x_business_id:
        raise PlatformError(400, "BUSINESS_CONTEXT_REQUIRED", "X-Business-ID is required")
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        # Repository membership lookup is user-scoped and RLS-protected.
        memberships = await repo.list_memberships()
        for membership in memberships:
            if membership.get("business_id") == x_business_id:
                role = "owner" if membership.get("role_key") == "owner" else ""
                if role != "owner":
                    assignment = next(
                        (
                            item for item in membership.get("branch_assignments", [])
                            if item.get("branch_id") == x_branch_id
                            and normalized_label(item.get("status", "")) == "active"
                        ),
                        None,
                    )
                    if not assignment:
                        raise PlatformError(
                            403, "TENANT_ACCESS_DENIED", "No authorised membership for this branch"
                        )
                    role = assignment.get("role_key", "")
                if not valid_membership_role(
                    membership,
                    role,
                    x_branch_id or None,
                ):
                    raise PlatformError(
                        403, "TENANT_ACCESS_DENIED", "No authorised membership for this branch"
                    )
                return {**membership, "role": role, "branch_id": x_branch_id or None}
        raise PlatformError(403, "TENANT_ACCESS_DENIED", "No authorised membership for this business")
    return authorisation.membership(user_id, x_business_id)


@app.get("/api/v1/business/{business_id}/billing")
async def business_billing(
    business_id: str,
    authorization: str = Header(default="", alias="Authorization"),
    x_business_id: str = Header(default="", alias="X-Business-ID"),
    user_id: str = Depends(identity_from_header),
):
    if business_id != x_business_id:
        raise PlatformError(404, "BUSINESS_NOT_FOUND", "Business not found.")
    if settings.app_env != "production":
        raise PlatformError(501, "BILLING_NOT_CONNECTED", "Persistent billing is not configured.")
    repository = platform_repository(authorization)
    try:
        membership = next(
            (
                item for item in await repository.list_memberships()
                if item.get("business_id") == business_id
            ),
            None,
        )
        if not membership or membership.get("role_key") != "owner":
            raise PlatformError(403, "BILLING_ACCESS_DENIED", "Only the business owner can view billing.")
        subscription = await repository.get_business_subscription(business_id)
        invoices = await repository.list_invoices(business_id)
    except PlatformError:
        raise
    except (RepositoryError, httpx.HTTPError) as exc:
        raise PlatformError(503, "BILLING_UNAVAILABLE", "Billing information is unavailable.") from exc
    return {
        "business_id": business_id,
        "subscription": subscription,
        "invoices": invoices,
    }


@app.get("/api/v1/business/{business_id}/invitations")
async def list_invitations(
    business_id: str,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        try:
            records = await repo.list_invitations(business_id)
            return {"invitations": records}
        except Exception as exc:
            raise PlatformError(502, "DATABASE_UNAVAILABLE", "Persistent database unavailable") from exc
    membership = authorisation.require_permission(
        user_id,
        business_id,
        Permission.BUSINESS_MEMBERS_MANAGE,
    )
    invitations = [
        {key: value for key, value in invitation.items() if key not in ("token_hash", "invitation_token")}
        for invitation in store.invitations.values()
        if invitation["business_id"] == business_id
    ]
    return {"invitations": invitations}


@app.post("/api/v1/business/{business_id}/invitations", status_code=201)
async def create_invitation(
    business_id: str,
    payload: InvitationRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        try:
            return await repo.create_invitation({
                "business_id": business_id,
                "employee_name": payload.employee_name,
                "email": payload.email,
                "username": payload.username,
                "role_key": payload.role_key,
            })
        except Exception as exc:
            raise PlatformError(409, "INVITATION_CREATE_FAILED", "Invitation could not be created") from exc
    authorisation.require_permission(
        user_id,
        business_id,
        Permission.BUSINESS_MEMBERS_MANAGE,
    )
    try:
        invitation = store.create_invitation(
            business_id,
            user_id,
            payload.employee_name,
            payload.email,
            payload.username,
            payload.role_key,
        )
    except ValueError as exc:
        raise PlatformError(422, "INVITATION_ROLE_INVALID", str(exc)) from exc
    store.audit_event(user_id, "business_invitation.created", invitation["id"])
    return {
        key: value for key, value in invitation.items()
        if key not in ("token_hash",)
    }


@app.post("/api/v1/invitations/accept")
async def accept_invitation(
    invitation_token: str,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        try:
            return await repo.accept_invitation(invitation_token)
        except Exception as exc:
            raise PlatformError(409, "INVITATION_ACCEPT_FAILED", "Invitation could not be accepted") from exc
    import hashlib
    token_hash = hashlib.sha256(invitation_token.encode()).hexdigest()
    invitation = next(
        (item for item in store.invitations.values() if item["token_hash"] == token_hash),
        None,
    )
    if not invitation:
        raise PlatformError(404, "INVITATION_INVALID", "Invitation is invalid")
    if invitation["status"] != "PENDING":
        raise PlatformError(409, "INVITATION_NOT_PENDING", "Invitation has already been used or revoked")
    expires = datetime.fromisoformat(invitation["expires_at"])
    if expires <= datetime.now(timezone.utc):
        invitation["status"] = "EXPIRED"
        raise PlatformError(410, "INVITATION_EXPIRED", "Invitation has expired")
    user = store.users.get(user_id)
    if not user or user["email"].lower() != invitation["email"].lower():
        raise PlatformError(403, "INVITATION_EMAIL_MISMATCH", "Invitation is bound to another email")
    membership_id = str(__import__("uuid").uuid4())
    store.memberships[membership_id] = {
        "id": membership_id,
        "business_id": invitation["business_id"],
        "user_id": user_id,
        "role": invitation["role_key"],
        "username": invitation["username"],
        "is_active": True,
    }
    invitation["status"] = "ACCEPTED"
    store.audit_event(user_id, "business_invitation.accepted", invitation["id"])
    return {
        "business_id": invitation["business_id"],
        "role": invitation["role_key"],
        "status": "ACTIVE",
    }


@app.post("/api/v1/business/{business_id}/invitations/{invitation_id}/revoke")
async def revoke_invitation(
    business_id: str,
    invitation_id: str,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        try:
            await repo.revoke_invitation(invitation_id)
            return {"id": invitation_id, "status": "REVOKED"}
        except Exception as exc:
            raise PlatformError(409, "INVITATION_REVOKE_FAILED", "Invitation could not be revoked") from exc
    authorisation.require_permission(
        user_id,
        business_id,
        Permission.BUSINESS_MEMBERS_MANAGE,
    )
    invitation = store.invitations.get(invitation_id)
    if not invitation or invitation["business_id"] != business_id:
        raise PlatformError(404, "INVITATION_NOT_FOUND", "Invitation not found")
    if invitation["status"] != "PENDING":
        raise PlatformError(409, "INVITATION_NOT_PENDING", "Invitation cannot be revoked")
    invitation["status"] = "REVOKED"
    store.audit_event(user_id, "business_invitation.revoked", invitation_id)
    return {"id": invitation_id, "status": "REVOKED"}


@app.get("/api/v1/entitlements")
async def entitlements(
    authorization: str = Header(default="", alias="Authorization"),
    membership: dict = Depends(resolve_business_context),
):
    business_id = membership["business_id"]
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        records = await repo.list_entitlements(business_id)
        return {
            "business_id": business_id,
            "entitlements": sorted(
                record["product"]["key"] for record in records
                if record.get("product")
            ),
        }
    return {
        "business_id": business_id,
        "entitlements": sorted(store.entitlements.get(business_id, set())),
    }


@app.get("/api/v1/retail/products")
async def retail_products(
    authorization: str = Header(default="", alias="Authorization"),
    membership: dict = Depends(resolve_business_context),
):
    if settings.app_env != "production":
        raise PlatformError(501, "RETAILOS_NOT_CONNECTED", "Live RetailOS integration is not configured")
    platform_repo = platform_repository(authorization)
    entitlements = await platform_repo.list_entitlements(membership["business_id"])
    if not any(record.get("product", {}).get("key") == "retailos" for record in entitlements):
        raise PlatformError(403, "PRODUCT_NOT_ENTITLED", "RetailOS entitlement is missing")
    repo = SupabaseRetailOSRepository(
        settings.supabase_url,
        settings.supabase_anon_key,
        authorization.removeprefix("Bearer ").strip(),
    )
    try:
        return {"products": await repo.list_products(membership["business_id"])}
    except Exception as exc:
        raise PlatformError(502, "LEGACY_RETAIL_UNAVAILABLE", "Legacy RetailOS data could not be read") from exc


@app.get("/api/v1/retail/inventory")
async def retail_inventory(
    authorization: str = Header(default="", alias="Authorization"),
    membership: dict = Depends(resolve_business_context),
):
    if settings.app_env != "production":
        raise PlatformError(501, "RETAILOS_NOT_CONNECTED", "Live RetailOS integration is not configured")
    platform_repo = platform_repository(authorization)
    entitlements = await platform_repo.list_entitlements(membership["business_id"])
    if not any(record.get("product", {}).get("key") == "retailos" for record in entitlements):
        raise PlatformError(403, "PRODUCT_NOT_ENTITLED", "RetailOS entitlement is missing")
    repo = SupabaseRetailOSRepository(
        settings.supabase_url,
        settings.supabase_anon_key,
        authorization.removeprefix("Bearer ").strip(),
    )
    try:
        return {"inventory": await repo.list_inventory_balances(membership["business_id"])}
    except Exception as exc:
        raise PlatformError(502, "LEGACY_RETAIL_UNAVAILABLE", "Legacy RetailOS data could not be read") from exc


@app.get("/api/v1/retail/sales")
async def retail_sales(
    authorization: str = Header(default="", alias="Authorization"),
    membership: dict = Depends(resolve_business_context),
):
    if settings.app_env != "production":
        raise PlatformError(501, "RETAILOS_NOT_CONNECTED", "Live RetailOS integration is not configured")
    platform_repo = platform_repository(authorization)
    entitlements = await platform_repo.list_entitlements(membership["business_id"])
    if not any(record.get("product", {}).get("key") == "retailos" for record in entitlements):
        raise PlatformError(403, "PRODUCT_NOT_ENTITLED", "RetailOS entitlement is missing")
    repo = SupabaseRetailOSRepository(
        settings.supabase_url,
        settings.supabase_anon_key,
        authorization.removeprefix("Bearer ").strip(),
    )
    try:
        return {"sales": await repo.list_sales(membership["business_id"])}
    except Exception as exc:
        raise PlatformError(502, "LEGACY_RETAIL_UNAVAILABLE", "Legacy RetailOS data could not be read") from exc


@app.post("/api/v1/entitlements/{product_key}")
async def grant_entitlement(
    product_key: str,
    authorization: str = Header(default="", alias="Authorization"),
    membership: dict = Depends(resolve_business_context),
):
    allowed_products = {"retailos", "nynsa-ai", "nynsa-web", "nynsa-systems", "nynsa-robotics"}
    if product_key not in allowed_products:
        raise PlatformError(404, "PRODUCT_NOT_FOUND", "Unknown product key")
    role = membership["role"]
    if role not in ("owner",):
        raise PlatformError(403, "PERMISSION_DENIED", "Only a business owner can grant entitlements")
    business_id = membership["business_id"]
    if settings.app_env == "production":
        raise PlatformError(
            501,
            "BILLING_NOT_CONNECTED",
            "Product access changes are unavailable until billing is connected.",
        )
    store.entitlements.setdefault(business_id, set()).add(product_key)
    actor_id = membership["user_id"]
    store.audit_event(actor_id, "entitlement.granted", product_key)
    return {
        "business_id": business_id,
        "entitlements": sorted(store.entitlements[business_id]),
    }


@app.post("/api/v1/applications", status_code=201)
async def submit_application(
    payload: ApplicationRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        try:
            record = await repo.create_application({
                "applicant_id": user_id,
                "business_name": payload.business_name,
                "business_category": None,
                "contact_email": None,
                "contact_phone": None,
                "country": "Ghana",
                "requested_products": [],
                "registration_details": {},
                "status": "SUBMITTED",
            })
        except Exception as exc:
            raise PlatformError(409, "APPLICATION_CREATE_FAILED", "Application could not be created") from exc
        return record
    try:
        return store.create_application(user_id, payload.model_dump())
    except ValueError as exc:
        raise PlatformError(409, "APPLICATION_EXISTS", str(exc)) from exc


@app.get("/api/v1/applications")
async def list_applications(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        try:
            return await repo.list_applications()
        except Exception as exc:
            raise PlatformError(502, "DATABASE_UNAVAILABLE", "Persistent database unavailable") from exc
    configured_admins = {
        item.strip()
        for item in settings.platform_admin_user_ids.split(",")
        if item.strip()
    }
    if user_id in configured_admins:
        return list(store.applications.values())
    return [
        application for application in store.applications.values()
        if application["owner_id"] == user_id
    ]


@app.post("/api/v1/applications/{application_id}/approve")
async def approve_application(
    application_id: str,
    authorization: str = Header(default="", alias="Authorization"),
    x_business_id: str = Header(default="", alias="X-Business-ID"),
    user_id: str = Depends(identity_from_header),
):
    if x_business_id:
        raise PlatformError(400, "INVALID_ADMIN_REQUEST", "Platform approval has no business context")
    if settings.app_env == "production":
        repo = platform_repository(authorization)
        try:
            return await repo.approve_application(application_id)
        except Exception as exc:
            raise PlatformError(409, "APPLICATION_APPROVAL_FAILED", "Approval could not be completed") from exc
    configured_admins = {
        item.strip()
        for item in settings.platform_admin_user_ids.split(",")
        if item.strip()
    }
    if settings.app_env == "production" or user_id not in configured_admins:
        raise PlatformError(
            403,
            "PLATFORM_ADMIN_REQUIRED",
            "An explicitly configured platform administrator is required",
        )
    try:
        return store.approve_application(application_id, user_id)
    except KeyError as exc:
        raise PlatformError(404, "APPLICATION_NOT_FOUND", str(exc)) from exc
    except ValueError as exc:
        raise PlatformError(409, "APPLICATION_NOT_APPROVABLE", str(exc)) from exc


@app.get("/api/v1/audit")
def audit(user_id: str = Depends(identity_from_header)):
    return {"events": deepcopy(store.audit)}


@app.get("/api/v1/notifications")
def notifications(user_id: str = Depends(identity_from_header)):
    if not store.notifications:
        return {"notifications": [], "empty": True}
    return {
        "notifications": [
            item for item in store.notifications
            if item.get("user_id") == user_id
        ]
    }


@app.post("/api/v1/subscriptions/transition")
def transition_subscription(
    payload: SubscriptionTransitionRequest,
    user_id: str = Depends(identity_from_header),
):
    from backend.domain import Permission
    from backend.subscriptions import SubscriptionState, transition_subscription

    authorisation.require_permission(
        user_id,
        payload.business_id,
        Permission.BUSINESS_SETTINGS_MANAGE,
    )
    try:
        current = store.subscriptions.get(
            payload.business_id,
            {"state": SubscriptionState.PENDING.value},
        )
        target = SubscriptionState(payload.target_state)
        state = transition_subscription(
            SubscriptionState(current["state"]),
            target,
        )
    except (ValueError, KeyError) as exc:
        raise PlatformError(
            409,
            "INVALID_SUBSCRIPTION_TRANSITION",
            str(exc),
        ) from exc
    record = {
        "business_id": payload.business_id,
        "state": state.value,
        "updated_by": user_id,
    }
    store.subscriptions[payload.business_id] = record
    store.audit_event(user_id, "subscription.transitioned", payload.business_id)
    return record


@app.post("/api/v1/support/access-requests", status_code=201)
def request_support_access(
    payload: SupportAccessRequest,
    user_id: str = Depends(identity_from_header),
):
    authorisation.membership(user_id, payload.business_id)
    request_id = str(__import__("uuid").uuid4())
    record = {
        "id": request_id,
        "business_id": payload.business_id,
        "requester_id": user_id,
        "reason": payload.reason,
        "requested_scope": payload.requested_scope,
        "expires_at": payload.expires_at,
        "status": "PENDING_APPROVAL",
    }
    store.support_requests[request_id] = record
    store.audit_event(user_id, "support_access.requested", request_id)
    return record


@app.post("/api/v1/ai/test")
def test_ai(
    prompt: str,
    user_id: str = Depends(identity_from_header),
):
    from backend.ai import DeterministicTestProvider
    memberships = store.memberships_for(user_id)
    if not memberships:
        raise PlatformError(
            403,
            "NO_TENANT_CONTEXT",
            "AI test requests require an authorised business membership",
        )
    provider = DeterministicTestProvider()
    import asyncio
    result = asyncio.run(provider.generate(prompt, memberships[0]["business_id"]))
    return {"provider": "deterministic-test", "response": result}


@app.get("/api/v1/products")
def products():
    return {
        "products": [
            {"key": "retailos", "name": "RetailOS", "availability": "AVAILABLE"},
            {"key": "nynsa-ai", "name": "NYNSA AI", "availability": "IN_DEVELOPMENT"},
            {"key": "nynsa-web", "name": "NYNSA Web", "availability": "PLANNED"},
            {"key": "nynsa-systems", "name": "NYNSA Systems", "availability": "PLANNED"},
            {"key": "nynsa-robotics", "name": "NYNSA Robotics", "availability": "PLANNED"},
        ]
    }


@app.get("/api/v1/business/{business_id}/permission-check")
def permission_check(
    business_id: str,
    permission: str,
    user_id: str = Depends(identity_from_header),
):
    from backend.domain import Permission
    try:
        required = Permission(permission)
    except ValueError as exc:
        raise PlatformError(400, "UNKNOWN_PERMISSION", "Unknown permission") from exc
    authorisation.require_permission(user_id, business_id, required)
    return {"allowed": True, "permission": permission, "business_id": business_id}


app.mount("/assets", StaticFiles(directory=ROOT / "frontend"), name="assets")


@app.get("/")
def landing():
    return FileResponse(ROOT / "frontend" / "index.html")

