from contextlib import asynccontextmanager
from copy import deepcopy
from pathlib import Path
import httpx
import hashlib
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.config import get_settings
from backend.domain import ApplicationStatus, Permission
from backend.errors import PlatformError, platform_error_handler
from backend.services import AuthorisationService
from backend.store import InMemoryStore
from backend.auth import AuthenticationError, InMemoryDevelopmentAuth, SupabaseAuthAdapter
from backend.repositories import SupabasePlatformRepository, SupabaseRetailOSRepository


ROOT = Path(__file__).resolve().parent.parent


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


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=2048)


class PasswordResetRequest(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class AdminLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    position: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class BusinessLoginRequest(BaseModel):
    business_id: str = Field(min_length=3, max_length=32)
    business_name: str = Field(min_length=2, max_length=160)
    position: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    username: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class InvitationRequest(BaseModel):
    employee_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=3, max_length=254)
    username: str = Field(min_length=2, max_length=100)
    role_key: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.app_env == "production":
        missing = [
            name for name, value in (
                ("SUPABASE_URL", settings.supabase_url),
                ("SUPABASE_ANON_KEY", settings.supabase_anon_key),
            ) if not value
        ]
        if missing:
            raise RuntimeError(
                "Production startup blocked: required Supabase configuration is missing"
            )
    yield


app = FastAPI(
    title="NYNSA TECH Platform API",
    version="0.1.0",
    lifespan=lifespan,
)
settings = get_settings()
store = InMemoryStore()
authorisation = AuthorisationService(store)
development_auth = InMemoryDevelopmentAuth(store.development_tokens)
supabase_auth = SupabaseAuthAdapter(
    settings.supabase_url,
    settings.supabase_anon_key,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Business-ID"],
)
app.add_exception_handler(PlatformError, platform_error_handler)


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
            subject = await supabase_auth.verify_bearer_token(token)
        except AuthenticationError as exc:
            raise PlatformError(401, "UNAUTHENTICATED", str(exc)) from exc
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


@app.get("/api/v1/ready")
async def readiness():
    database_status = "not_configured"
    if settings.supabase_configured:
        database_status = "configured"
        if settings.app_env == "production":
            try:
                async with httpx.AsyncClient(timeout=5) as client:
                    response = await client.get(
                        f"{settings.supabase_url.rstrip('/')}/rest/v1/nynsa.products",
                        headers={"apikey": settings.supabase_anon_key},
                        params={"select":"id","limit":"1"},
                    )
                database_status = "reachable" if response.status_code < 500 else "unreachable"
            except httpx.HTTPError:
                database_status = "unreachable"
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
async def me(user_id: str = Depends(identity_from_header)):
    return account(user_id=user_id)


@app.post("/api/v1/auth/signup")
async def auth_signup(payload: EmailPasswordRequest):
    if not settings.supabase_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Supabase Auth is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/signup",
            headers={"apikey": settings.supabase_anon_key, "Content-Type": "application/json"},
            json={"email": payload.email, "password": payload.password},
        )
    if response.status_code >= 400:
        raise PlatformError(400, "AUTH_SIGNUP_FAILED", "The account could not be created")
    return response.json()


@app.post("/api/v1/auth/login")
async def auth_login(payload: EmailPasswordRequest):
    if not settings.supabase_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Supabase Auth is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=password",
            headers={"apikey": settings.supabase_anon_key, "Content-Type": "application/json"},
            json={"email": payload.email, "password": payload.password},
        )
    if response.status_code >= 400:
        raise PlatformError(401, "AUTH_INVALID", "Email or password is incorrect")
    return response.json()


@app.post("/api/v1/auth/recover")
async def auth_recover(payload: RecoveryRequest):
    if not settings.supabase_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Supabase Auth is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        await client.post(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/recover",
            headers={"apikey": settings.supabase_anon_key, "Content-Type": "application/json"},
            json={"email": payload.email},
        )
    return {"message": "If the account exists, password reset instructions will be sent."}


@app.post("/api/v1/auth/logout")
async def auth_logout(
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "development" and authorization.startswith("Bearer "):
        return {"status": "signed_out"}
    if settings.supabase_configured and authorization.startswith("Bearer "):
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/logout",
                headers={
                    "apikey": settings.supabase_anon_key,
                    "Authorization": authorization,
                },
            )
    return {"status": "signed_out"}


@app.post("/api/v1/auth/refresh")
async def auth_refresh(payload: RefreshRequest):
    if not settings.supabase_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Supabase Auth is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=refresh_token",
            headers={"apikey": settings.supabase_anon_key, "Content-Type": "application/json"},
            json={"refresh_token": payload.refresh_token},
        )
    if response.status_code >= 400:
        raise PlatformError(401, "AUTH_SESSION_EXPIRED", "The session could not be refreshed")
    return response.json()


@app.post("/api/v1/auth/reset-password")
async def auth_reset_password(
    payload: PasswordResetRequest,
    authorization: str = Header(default="", alias="Authorization"),
    user_id: str = Depends(identity_from_header),
):
    if settings.app_env == "development":
        raise PlatformError(501, "DEV_PASSWORD_RESET_DISABLED", "Use Supabase Auth in a configured environment")
    if not settings.supabase_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Supabase Auth is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.put(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
            headers={"apikey": settings.supabase_anon_key, "Authorization": authorization, "Content-Type": "application/json"},
            json={"password": payload.password},
        )
    if response.status_code >= 400:
        raise PlatformError(400, "PASSWORD_RESET_FAILED", "The password could not be updated")
    return {"status": "password_updated"}


@app.post("/api/v1/auth/admin/login")
async def admin_login(payload: AdminLoginRequest):
    if settings.app_env == "development":
        user = next(
            (item for item in store.users.values() if item["email"] == payload.email.lower()),
            None,
        )
        if not user:
            raise PlatformError(401, "AUTH_INVALID", "Sign-in could not be completed")
        admin = store.platform_admins.get(user["id"])
        if not admin or not admin["is_active"] or admin["position"] != payload.position:
            raise PlatformError(403, "ADMIN_AUTHORITY_DENIED", "The account is not assigned to this position")
        return {
            "access_token": f"dev-{user['id']}",
            "destination": admin["destination"],
            "position": admin["position"],
        }
    if not settings.supabase_configured:
        raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Supabase Auth is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=password",
            headers={"apikey": settings.supabase_anon_key, "Content-Type": "application/json"},
            json={"email": payload.email, "password": payload.password},
        )
    if response.status_code >= 400:
        raise PlatformError(401, "AUTH_INVALID", "Incorrect password or account status")
    session = response.json()
    subject = await supabase_auth.verify_bearer_token(session["access_token"])
    admin = store.platform_admins.get(subject)
    if not admin or not admin["is_active"] or admin["position"] != payload.position:
        raise PlatformError(403, "ADMIN_AUTHORITY_DENIED", "The account is not assigned to this position")
    return {
        "access_token": session["access_token"],
        "refresh_token": session.get("refresh_token"),
        "destination": admin["destination"],
        "position": admin["position"],
    }


@app.post("/api/v1/auth/business/login")
async def business_login(payload: BusinessLoginRequest):
    if settings.app_env == "development":
        user = next(
            (item for item in store.users.values() if item["email"] == payload.email.lower()),
            None,
        )
        if not user:
            raise PlatformError(401, "AUTH_INVALID", "Sign-in could not be completed")
        business = next(
            (
                item for item in store.businesses.values()
                if item.get("public_id") == payload.business_id
                and item["name"].lower() == payload.business_name.lower()
            ),
            None,
        )
        if not business:
            raise PlatformError(403, "BUSINESS_NOT_VERIFIED", "The business ID and name could not be verified")
        role_aliases = {
            "business owner": "owner",
            "owner": "owner",
            "business manager": "manager",
            "manager": "manager",
            "receptionist": "receptionist",
            "accountant": "accountant",
        }
        expected_role = role_aliases.get(payload.position.lower())
        if not expected_role:
            raise PlatformError(403, "POSITION_NOT_VERIFIED", "The submitted position is not recognised")
        membership = next(
            (
                item for item in store.memberships.values()
                if item["business_id"] == business["id"]
                and item["user_id"] == user["id"]
                and item["is_active"]
                and item["username"].lower() == payload.username.lower()
                and item["role"] == expected_role
            ),
            None,
        )
        if not membership:
            raise PlatformError(403, "MEMBERSHIP_NOT_VERIFIED", "The employee assignment could not be verified")
        role_destinations = {
            "owner": "/business/overview",
            "manager": "/business/operations",
            "receptionist": "/business/pos",
            "accountant": "/business/finance",
        }
        return {
            "access_token": f"dev-{user['id']}",
            "business_id": business["id"],
            "destination": role_destinations[membership["role"]],
            "role": membership["role"],
        }
    raise PlatformError(503, "SUPABASE_NOT_CONFIGURED", "Persistent business authentication is not configured")


@app.post("/api/v1/users/register", status_code=201)
def register(payload: RegisterRequest):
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
        return {
            "workspaces": [
                {
                    "business": membership.get("business"),
                    "membership": membership,
                }
                for membership in memberships
            ]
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
        except Exception as exc:
            raise PlatformError(404, "PROFILE_NOT_FOUND", "Profile not found") from exc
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
                return membership
        raise PlatformError(403, "TENANT_ACCESS_DENIED", "No authorised membership for this business")
    return authorisation.membership(user_id, x_business_id)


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
        repo = platform_repository(authorization)
        try:
            await repo.grant_entitlement(business_id, product_key)
        except Exception as exc:
            raise PlatformError(409, "ENTITLEMENT_GRANT_FAILED", "Entitlement could not be granted") from exc
        records = await repo.list_entitlements(business_id)
        return {
            "business_id": business_id,
            "entitlements": sorted(
                record["product"]["key"] for record in records
                if record.get("product")
            ),
        }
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

