from fastapi.testclient import TestClient
from pathlib import Path
import asyncio
import backend.app as platform_app
import httpx
import pytest
from pydantic import ValidationError

from backend.app import BusinessLoginRequest, app, probe_database, settings, user_requires_mfa


client = TestClient(app)


@pytest.mark.parametrize(
    ("status_code", "expected_error"),
    [
        (401, platform_app.RepositoryError),
        (404, platform_app.RecordNotFound),
        (503, platform_app.RepositoryError),
    ],
)
def test_supabase_repository_errors_preserve_upstream_status(
    status_code,
    expected_error,
):
    repository = platform_app.SupabasePlatformRepository(
        "https://database.example",
        "test-publishable",
        "test-access-token",
        "test-secret",
    )

    with pytest.raises(expected_error) as error:
        repository.handle(httpx.Response(status_code))

    assert error.value.status_code == status_code


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_me_awaits_profile_lookup_and_forwards_authorization(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000030"
    observed_authorization = []
    monkeypatch.setattr(settings, "app_env", "production")

    class FakeRepository:
        async def get_profile(self):
            return {"id": user_id, "display_name": "Admin", "disabled": False}

    monkeypatch.setattr(
        platform_app,
        "platform_repository",
        lambda authorization: (
            observed_authorization.append(authorization) or FakeRepository()
        ),
    )
    platform_app.app.dependency_overrides[platform_app.identity_from_header] = (
        lambda: user_id
    )
    try:
        response = client.get(
            "/api/v1/me",
            headers={"Authorization": "Bearer verified-access-token"},
        )
    finally:
        platform_app.app.dependency_overrides.pop(
            platform_app.identity_from_header,
            None,
        )

    assert response.status_code == 200
    assert response.json()["id"] == user_id
    assert observed_authorization == ["Bearer verified-access-token"]


@pytest.mark.parametrize(
    ("upstream_status", "expected_status"),
    [(401, 401), (403, 403), (503, 503)],
)
def test_me_preserves_profile_failure_status(
    monkeypatch,
    caplog,
    upstream_status,
    expected_status,
):
    caplog.set_level("INFO", logger="backend.app")
    user_id = "20000000-0000-0000-0000-000000000031"
    monkeypatch.setattr(settings, "app_env", "production")

    class FakeRepository:
        async def get_profile(self):
            raise platform_app.RepositoryError("private upstream response", upstream_status)

    monkeypatch.setattr(
        platform_app,
        "platform_repository",
        lambda authorization: FakeRepository(),
    )
    platform_app.app.dependency_overrides[platform_app.identity_from_header] = (
        lambda: user_id
    )
    try:
        response = client.get(
            "/api/v1/me",
            headers={"Authorization": "Bearer verified-access-token"},
        )
    finally:
        platform_app.app.dependency_overrides.pop(
            platform_app.identity_from_header,
            None,
        )

    assert response.status_code == expected_status
    assert "private upstream response" not in response.text
    assert "stage=session_account_lookup outcome=failure" in caplog.text
    assert f"http_status={expected_status}" in caplog.text
    assert "private upstream response" not in caplog.text


def test_recovery_frontend_origin_uses_production_default_when_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "frontend_origin", "")
    monkeypatch.setattr(settings, "app_env", "production")

    assert settings.recovery_frontend_origin == "https://nynsa-tech-platform.vercel.app"


def test_production_responses_include_security_headers(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")

    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["strict-transport-security"] == "max-age=31536000"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert response.headers["cross-origin-resource-policy"] == "same-origin"
    assert response.headers["cache-control"] == "no-store"
    assert "img-src 'self' data:" in response.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_readiness_does_not_claim_external_services():
    response = client.get("/api/v1/ready")
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "ready"
    assert body["mode"] == "in_memory_development"
    assert body["supabase"] in ("configured", "not_configured")


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [(200, True), (401, False), (404, False), (503, False)],
)
def test_database_probe_checks_nynsa_schema_and_rejects_http_errors(
    monkeypatch,
    status_code,
    expected,
):
    class FakeResponse:
        def __init__(self, status):
            self.status_code = status

    class FakeClient:
        def __init__(self, *, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, *, headers, params):
            assert url == "https://database.example/rest/v1/products"
            assert headers["Accept-Profile"] == "nynsa"
            assert headers["apikey"] == "test-secret"
            assert headers["Authorization"] == "Bearer test-secret"
            assert params == {"select": "id", "limit": "1"}
            return FakeResponse(status_code)

    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr("backend.app.httpx.AsyncClient", FakeClient)

    assert asyncio.run(probe_database()) is expected


@pytest.mark.parametrize(
    ("reachable", "expected_status", "expected_database"),
    [(True, 200, "reachable"), (False, 503, "unreachable")],
)
def test_production_readiness_requires_database_probe(
    monkeypatch,
    reachable,
    expected_status,
    expected_database,
):
    async def database_probe():
        return reachable

    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr("backend.app.probe_database", database_probe)

    response = client.get("/api/v1/ready")

    assert response.status_code == expected_status
    if expected_status == 503:
        assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    else:
        assert response.json()["database"] == expected_database


def test_register_and_application_workflow():
    register = client.post("/api/v1/users/register", json={
        "email": "owner@example.com",
        "display_name": "Test Owner",
    })
    assert register.status_code == 201
    user_id = register.json()["id"]

    application = client.post(
        "/api/v1/applications",
        headers={"X-User-ID": user_id},
        json={"business_name": "Test Business"},
    )
    assert application.status_code == 201
    assert application.json()["status"] == "PENDING_REVIEW"

    workspaces = client.get(
        "/api/v1/workspaces",
        headers={"X-User-ID": user_id},
    )
    assert workspaces.status_code == 200
    assert workspaces.json()["workspaces"] == []


def test_cross_tenant_permission_denial():
    register = client.post("/api/v1/users/register", json={
        "email": "cross@example.com",
        "display_name": "Cross Tenant",
    })
    user_id = register.json()["id"]

    response = client.get(
        "/api/v1/business/not-a-business/permission-check",
        params={"permission": "retail.sales.create"},
        headers={"X-User-ID": user_id},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "TENANT_ACCESS_DENIED"


def test_duplicate_application_is_rejected():
    register = client.post("/api/v1/users/register", json={
        "email": "duplicate@example.com",
        "display_name": "Duplicate Owner",
    })
    user_id = register.json()["id"]
    headers = {"X-User-ID": user_id}
    first = client.post(
        "/api/v1/applications",
        headers=headers,
        json={"business_name": "Duplicate Business"},
    )
    second = client.post(
        "/api/v1/applications",
        headers=headers,
        json={"business_name": "Duplicate Business"},
    )
    assert first.status_code == 201
    assert second.status_code == 409


def test_approval_is_idempotent_and_provisions_owner():
    register = client.post("/api/v1/users/register", json={
        "email": "approval@example.com",
        "display_name": "Approval Owner",
    })
    user_id = register.json()["id"]
    headers = {"X-User-ID": user_id}
    application = client.post(
        "/api/v1/applications",
        headers=headers,
        json={"business_name": "Approved Business"},
    ).json()
    settings.app_env = "development"
    settings.platform_admin_user_ids = user_id

    first = client.post(
        f"/api/v1/applications/{application['id']}/approve",
        headers=headers,
    )
    second = client.post(
        f"/api/v1/applications/{application['id']}/approve",
        headers=headers,
    )
    assert first.status_code == 200
    assert second.status_code == 200

    workspaces = client.get("/api/v1/workspaces", headers=headers)
    memberships = workspaces.json()["workspaces"]
    assert len(memberships) == 1
    assert memberships[0]["membership"]["role"] == "owner"


def test_product_availability_does_not_advertise_unbuilt_modules():
    response = client.get("/api/v1/products")
    products = {item["key"]: item["availability"] for item in response.json()["products"]}
    assert products["retailos"] == "AVAILABLE"
    assert products["nynsa-ai"] == "IN_DEVELOPMENT"
    assert products["nynsa-web"] == "PLANNED"


def test_subscription_transition_is_server_controlled():
    register = client.post("/api/v1/users/register", json={
        "email": "subscription@example.com",
        "display_name": "Subscription Owner",
    })
    user_id = register.json()["id"]
    settings.app_env = "development"
    settings.platform_admin_user_ids = user_id
    headers = {"X-User-ID": user_id}
    application = client.post(
        "/api/v1/applications",
        headers=headers,
        json={"business_name": "Subscription Business"},
    ).json()
    client.post(
        f"/api/v1/applications/{application['id']}/approve",
        headers=headers,
    )
    workspaces = client.get("/api/v1/workspaces", headers=headers).json()
    business_id = workspaces["workspaces"][0]["business"]["id"]

    active = client.post(
        "/api/v1/subscriptions/transition",
        headers=headers,
        json={"business_id": business_id, "target_state": "ACTIVE"},
    )
    invalid = client.post(
        "/api/v1/subscriptions/transition",
        headers=headers,
        json={"business_id": business_id, "target_state": "PENDING"},
    )
    assert active.status_code == 200
    assert active.json()["state"] == "ACTIVE"
    assert invalid.status_code == 409


def test_support_access_request_is_tenant_scoped():
    register = client.post("/api/v1/users/register", json={
        "email": "support@example.com",
        "display_name": "Support Requester",
    })
    user_id = register.json()["id"]
    response = client.post(
        "/api/v1/support/access-requests",
        headers={"X-User-ID": user_id},
        json={
            "business_id": "unknown-business",
            "reason": "Investigate an authorised reconciliation problem",
            "requested_scope": "Read-only reconciliation for 30 minutes",
            "expires_at": "2026-12-27T12:00:00Z",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "TENANT_ACCESS_DENIED"


def test_ai_test_route_requires_tenant_and_never_calls_live_provider():
    register = client.post("/api/v1/users/register", json={
        "email": "ai@example.com",
        "display_name": "AI User",
    })
    user_id = register.json()["id"]
    response = client.post(
        "/api/v1/ai/test",
        params={"prompt": "Summarise this state"},
        headers={"X-User-ID": user_id},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NO_TENANT_CONTEXT"


def test_owner_cannot_access_another_business_workspace_or_subscription():
    def register(email: str, name: str):
        response = client.post("/api/v1/users/register", json={
            "email": email,
            "display_name": name,
        })
        return response.json()["id"]

    def approve_owner(owner_id: str, business_name: str):
        headers = {"X-User-ID": owner_id}
        application = client.post(
            "/api/v1/applications",
            headers=headers,
            json={"business_name": business_name},
        ).json()
        settings.app_env = "development"
        settings.platform_admin_user_ids = owner_id
        client.post(
            f"/api/v1/applications/{application['id']}/approve",
            headers=headers,
        )
        workspaces = client.get("/api/v1/workspaces", headers=headers).json()
        return workspaces["workspaces"][0]["business"]["id"]

    owner_a = register("owner-a@example.com", "Owner A")
    owner_b = register("owner-b@example.com", "Owner B")
    business_a = approve_owner(owner_a, "Business A")
    business_b = approve_owner(owner_b, "Business B")

    denied_permission = client.get(
        f"/api/v1/business/{business_b}/permission-check",
        params={"permission": "retail.sales.create"},
        headers={"X-User-ID": owner_a},
    )
    denied_subscription = client.post(
        "/api/v1/subscriptions/transition",
        headers={"X-User-ID": owner_a},
        json={"business_id": business_b, "target_state": "ACTIVE"},
    )
    denied_support = client.post(
        "/api/v1/support/access-requests",
        headers={"X-User-ID": owner_a},
        json={
            "business_id": business_b,
            "reason": "Attempting to access another tenant",
            "requested_scope": "Read-only support",
            "expires_at": "2026-12-27T12:00:00Z",
        },
    )

    assert denied_permission.status_code == 403
    assert denied_permission.json()["error"]["code"] == "TENANT_ACCESS_DENIED"
    assert denied_subscription.status_code == 403
    assert denied_subscription.json()["error"]["code"] == "TENANT_ACCESS_DENIED"
    assert denied_support.status_code == 403
    assert denied_support.json()["error"]["code"] == "TENANT_ACCESS_DENIED"
    assert business_a != business_b


def test_unauthenticated_and_non_admin_privileged_operations_are_denied():
    unauthenticated = client.get("/api/v1/workspaces")
    assert unauthenticated.status_code == 401

    register = client.post("/api/v1/users/register", json={
        "email": "non-admin@example.com",
        "display_name": "Non Admin",
    })
    user_id = register.json()["id"]
    settings.app_env = "development"
    settings.platform_admin_user_ids = ""
    application = client.post(
        "/api/v1/applications",
        headers={"X-User-ID": user_id},
        json={"business_name": "Admin Control Business"},
    ).json()
    denied = client.post(
        f"/api/v1/applications/{application['id']}/approve",
        headers={"X-User-ID": user_id},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PLATFORM_ADMIN_REQUIRED"


def test_bearer_development_identity_and_product_entitlements():
    register = client.post("/api/v1/users/register", json={
        "email": "entitlement@example.com",
        "display_name": "Entitlement Owner",
    })
    assert register.status_code == 201
    user = register.json()
    user_id = user["id"]
    bearer = {"Authorization": f"Bearer {user['development_token']}"}
    account = client.get("/api/v1/account", headers=bearer)
    assert account.status_code == 200
    assert account.json()["id"] == user_id

    application = client.post(
        "/api/v1/applications",
        headers=bearer,
        json={"business_name": "Entitlement Business"},
    ).json()
    settings.app_env = "development"
    settings.platform_admin_user_ids = user_id
    client.post(
        f"/api/v1/applications/{application['id']}/approve",
        headers=bearer,
    )
    workspace = client.get("/api/v1/workspaces", headers=bearer).json()
    business_id = workspace["workspaces"][0]["business"]["id"]
    context = {"Authorization": f"Bearer {user['development_token']}", "X-Business-ID": business_id}

    before = client.get("/api/v1/entitlements", headers=context)
    assert before.status_code == 200
    assert before.json()["entitlements"] == []

    granted = client.post("/api/v1/entitlements/retailos", headers=context)
    assert granted.status_code == 200
    assert granted.json()["entitlements"] == ["retailos"]

    denied_product = client.post("/api/v1/entitlements/unknown", headers=context)
    assert denied_product.status_code == 404


def test_missing_business_context_is_denied():
    register = client.post("/api/v1/users/register", json={
        "email": "context@example.com",
        "display_name": "Context User",
    })
    bearer = f"Bearer {register.json()['development_token']}"
    response = client.get(
        "/api/v1/entitlements",
        headers={"Authorization": bearer},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BUSINESS_CONTEXT_REQUIRED"


def test_supabase_auth_routes_fail_safely_when_not_configured():
    login = client.post("/api/v1/auth/login", json={
        "username": "login.user",
        "password": "StrongPass1!",
    })
    assert login.status_code == 503
    assert login.json()["error"]["code"] == "SUPABASE_NOT_CONFIGURED"

    signup = client.post("/api/v1/auth/signup", json={
        "email": "signup@example.com",
        "password": "StrongPass1!",
    })
    assert signup.status_code == 403
    assert signup.json()["error"]["code"] == "INVITATION_REQUIRED"

    business_login = client.post("/api/v1/auth/business/login", json={
        "business_id": "0001000001",
        "business_name": "Test Business",
        "position": "owner",
        "login_id": "login@example.com",
        "password": "StrongPass1!",
    })
    assert business_login.status_code == 503
    assert business_login.json()["error"]["code"] == "SUPABASE_NOT_CONFIGURED"

    admin_login = client.post("/api/v1/auth/admin/login", json={
        "nynsa_id": "NYN-2345-ABCD",
        "password": "StrongPass1!",
    })
    assert admin_login.status_code == 503
    refresh = client.post("/api/v1/auth/refresh", json={
        "refresh_token": "not-a-real-refresh-token",
        "portal": "business",
        "position": "owner",
    })
    assert refresh.status_code == 503


def test_username_login_requires_authenticated_context_selection(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000033"
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.8")

    class FakeRepository:
        async def resolve_username_email(self, username):
            assert username == "sam.staff"
            return "sam@example.com"

        async def is_active_session(self, session_id, subject):
            assert session_id == "test-session"
            assert subject == user_id
            return True

        async def get_profile(self):
            return {"id": user_id, "disabled": False}

        async def get_platform_admin(self, subject):
            return None

        async def list_memberships(self):
            return [
                {
                    "status": "ACTIVE",
                    "role_key": "owner",
                    "business": {
                        "business_uid": "0001000001",
                        "display_name": "Alpha Shop",
                        "status": "ACTIVE",
                    },
                },
                {
                    "status": "ACTIVE",
                    "role_key": "staff",
                    "business": {
                        "business_uid": "0002000002",
                        "display_name": "Beta Shop",
                        "status": "ACTIVE",
                    },
                    "branch_assignments": [
                        {
                            "role_key": "manager",
                            "status": "ACTIVE",
                            "branch": {"status": "ACTIVE"},
                        }
                    ],
                },
            ]

    async def no_rate_limit(*args):
        return False

    async def no_audit(*args, **kwargs):
        return None

    repository = FakeRepository()
    monkeypatch.setattr(platform_app, "system_repository", lambda: repository)
    monkeypatch.setattr(platform_app, "platform_repository", lambda authorization: repository)
    monkeypatch.setattr(platform_app, "check_signin_rate_limit", no_rate_limit)
    monkeypatch.setattr(platform_app, "record_auth_event", no_audit)
    signouts = []

    async def sign_in(email, password, client_ip):
        assert (email, password) == ("sam@example.com", "StrongPass1!")
        return {"access_token": "probe-session"}

    async def verify(token, client_ip):
        return {"sub": user_id, "session_id": "test-session"}

    async def sign_out(token, client_ip):
        signouts.append(token)

    delegated = []

    async def business_login(payload, request):
        delegated.append(payload)
        return {"portal": "business", "access_token": "verified-session"}

    monkeypatch.setattr(platform_app.supabase_auth, "sign_in_with_password", sign_in)
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify)
    monkeypatch.setattr(platform_app.supabase_auth, "sign_out_locally", sign_out)
    monkeypatch.setattr(platform_app, "business_login", business_login)

    options = client.post("/api/v1/auth/username/login", json={
        "username": "sam.staff",
        "password": "StrongPass1!",
    })
    assert options.status_code == 200
    assert options.json()["context_required"] is True
    assert {item["business_uid"] for item in options.json()["contexts"]} == {
        "0001000001",
        "0002000002",
    }
    assert "access_token" not in options.json()

    selected = client.post("/api/v1/auth/username/login", json={
        "username": "sam.staff",
        "password": "StrongPass1!",
        "business_uid": "0002000002",
        "position": "manager",
    })
    assert selected.status_code == 200
    assert selected.json()["portal"] == "business"
    assert delegated[0].business_name == "Beta Shop"
    assert delegated[0].position == "manager"
    assert delegated[0].login_id == "sam@example.com"
    assert len(signouts) == 2


def test_username_magic_link_is_revoked_before_username_is_returned(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000034"
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.8")
    signed_out = []

    class FakeRepository:
        async def get_username_for_user(self, subject):
            assert subject == user_id
            return "legacy-user-123456"

    async def verify(token, client_ip):
        assert token == "temporary-authentication-token"
        return {"sub": user_id, "email": "sam@example.com"}

    async def sign_out(token, client_ip):
        signed_out.append(token)

    async def no_audit(*args, **kwargs):
        return None

    monkeypatch.setattr(platform_app, "system_repository", lambda: FakeRepository())
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify)
    monkeypatch.setattr(platform_app.supabase_auth, "sign_out_locally", sign_out)
    monkeypatch.setattr(platform_app, "record_auth_event", no_audit)

    response = client.post(
        "/api/v1/auth/username/recover/verify-link",
        json={"access_token": "temporary-authentication-token"},
    )

    assert response.status_code == 200
    assert response.json() == {"username": "legacy-user-123456"}
    assert signed_out == ["temporary-authentication-token"]


@pytest.mark.parametrize(
    ("position", "destination"),
    [
        ("CEO", "/admin/ceo"),
        ("CTO", "/admin/cto"),
        ("COO", "/admin/coo"),
        ("CFO", "/admin/cfo"),
        ("Head of Marketing & Communications", "/admin/marketing"),
    ],
)
def test_admin_login_issues_session_without_mfa_and_uses_database_dashboard(
    monkeypatch,
    caplog,
    position,
    destination,
):
    caplog.set_level("INFO", logger="backend.app")
    user_id = "20000000-0000-0000-0000-000000000001"
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.4")

    class FakeRepository:
        async def is_active_session(self, session_id, subject):
            assert session_id == "test-session"
            assert subject == user_id
            return True

        async def get_profile(self):
            return {"id": user_id, "disabled": False, "must_change_password": False}

        async def get_platform_admin(self, subject):
            assert subject == user_id
            return {
                "user_id": user_id,
                "is_active": True,
                "position": position,
                "destination": destination,
            }

    class FakeSystemRepository:
        async def resolve_platform_admin_email(self, nynsa_id):
            assert nynsa_id == "NYN-2345-ABCD"
            return "admin@example.com"

    async def no_rate_limit(*args):
        return False

    async def sign_in(email, password, client_ip):
        assert email == "admin@example.com"
        assert password == "Aa1!bcde"
        return {"access_token": "verified-access", "refresh_token": "verified-refresh"}

    async def verify_token(token, client_ip=None):
        assert token == "verified-access"
        verify_calls.append(token)
        return {"sub": user_id, "session_id": "test-session", "aal": "aal1"}

    events = []
    verify_calls = []

    async def record_event(request, identifier, client_ip, result, action, **kwargs):
        events.append((result, action, kwargs))

    async def unexpected_mfa(*args, **kwargs):
        raise AssertionError("administrator sign-in must not invoke MFA")

    monkeypatch.setattr(platform_app, "check_signin_rate_limit", no_rate_limit)
    monkeypatch.setattr(platform_app, "system_repository", lambda: FakeSystemRepository())
    monkeypatch.setattr(platform_app, "platform_repository", lambda authorization: FakeRepository())
    monkeypatch.setattr(platform_app, "record_auth_event", record_event)
    monkeypatch.setattr(platform_app.supabase_auth, "sign_in_with_password", sign_in)
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify_token)
    monkeypatch.setattr(platform_app, "complete_mfa_if_required", unexpected_mfa)

    response = client.post("/api/v1/auth/admin/login", json={
        "nynsa_id": "NYN-2345-ABCD",
        "password": "Aa1!bcde",
    })

    assert response.status_code == 200
    assert response.json() == {
        "access_token": "verified-access",
        "refresh_token": "verified-refresh",
        "destination": destination,
        "position": position,
        "portal": "administrator",
        "must_change_password": False,
    }
    assert verify_calls == ["verified-access"]
    assert events[0][0:2] == ("SUCCESS", "authentication.admin_sign_in")
    assert "stage=admin_id_resolution outcome=success http_status=200" in caplog.text
    assert "stage=admin_access_token_verification outcome=success" in caplog.text
    assert "Aa1!bcde" not in caplog.text
    assert "NYN-2345-ABCD" not in caplog.text
    assert "verified-access" not in caplog.text


def test_admin_login_rejects_invalid_password_with_generic_response(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000001"
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.4")
    events = []

    class FakeSystemRepository:
        async def resolve_platform_admin_email(self, nynsa_id):
            return "admin@example.com"

    async def no_rate_limit(*args):
        return False

    async def invalid_password(*args):
        raise platform_app.AuthenticationError("private provider details")

    async def record_event(request, identifier, client_ip, result, action, **kwargs):
        events.append((result, action))

    async def sign_out(session, client_ip):
        assert session == {}

    monkeypatch.setattr(platform_app, "check_signin_rate_limit", no_rate_limit)
    monkeypatch.setattr(platform_app, "system_repository", lambda: FakeSystemRepository())
    monkeypatch.setattr(platform_app, "record_auth_event", record_event)
    monkeypatch.setattr(platform_app.supabase_auth, "sign_in_with_password", invalid_password)
    monkeypatch.setattr(platform_app, "sign_out_unreleased_session", sign_out)

    response = client.post(
        "/api/v1/auth/admin/login",
        json={"nynsa_id": "NYN-2345-ABCD", "password": "Aa1!bcde"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Those details don’t match."
    assert events == [("FAILURE", "authentication.admin_sign_in_failed")]


def test_admin_refresh_accepts_aal1_and_preserves_database_dashboard(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000001"
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.4")

    class FakeRepository:
        async def is_active_session(self, session_id, subject):
            assert session_id == "refreshed-session"
            assert subject == user_id
            return True

        async def get_profile(self):
            return {"id": user_id, "disabled": False, "must_change_password": False}

        async def get_platform_admin(self, subject):
            assert subject == user_id
            return {
                "is_active": True,
                "position": "CTO",
                "destination": "/admin/cto",
            }

    async def refresh_session(refresh_token, client_ip):
        assert refresh_token == "existing-refresh-token"
        return {"access_token": "refreshed-access-token", "refresh_token": "rotated-refresh"}

    async def verify_access_token(token, client_ip):
        assert token == "refreshed-access-token"
        return {
            "sub": user_id,
            "session_id": "refreshed-session",
            "aal": "aal1",
        }

    async def record_event(*args, **kwargs):
        return None

    monkeypatch.setattr(
        platform_app.supabase_auth,
        "refresh_session",
        refresh_session,
    )
    monkeypatch.setattr(
        platform_app.supabase_auth,
        "verify_access_token",
        verify_access_token,
    )
    monkeypatch.setattr(platform_app, "platform_repository", lambda _: FakeRepository())
    monkeypatch.setattr(platform_app, "record_auth_event", record_event)

    response = client.post(
        "/api/v1/auth/refresh",
        json={
            "refresh_token": "existing-refresh-token",
            "portal": "administrator",
            "position": "CTO",
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"] == "refreshed-access-token"
    assert response.json()["portal"] == "administrator"
    assert response.json()["position"] == "CTO"
    assert response.json()["destination"] == "/admin/cto"


@pytest.mark.parametrize(
    ("upstream_status", "expected_status", "expected_code"),
    [
        (401, 401, "AUTH_SESSION_EXPIRED"),
        (403, 403, "SESSION_ACCESS_DENIED"),
        (503, 503, "SESSION_REFRESH_UNAVAILABLE"),
    ],
)
def test_admin_refresh_preserves_upstream_session_check_status(
    monkeypatch,
    caplog,
    upstream_status,
    expected_status,
    expected_code,
):
    caplog.set_level("INFO", logger="backend.app")
    user_id = "20000000-0000-0000-0000-000000000032"
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.4")

    class FakeRepository:
        async def is_active_session(self, session_id, subject):
            raise platform_app.RepositoryError("private upstream text", upstream_status)

    async def refresh_session(refresh_token, client_ip):
        return {"access_token": "refreshed-access-token", "refresh_token": "rotated-refresh"}

    async def verify_access_token(token, client_ip):
        return {
            "sub": user_id,
            "session_id": "refreshed-session",
            "aal": "aal1",
        }

    monkeypatch.setattr(platform_app.supabase_auth, "refresh_session", refresh_session)
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify_access_token)
    monkeypatch.setattr(platform_app, "platform_repository", lambda _: FakeRepository())

    response = client.post(
        "/api/v1/auth/refresh",
        json={
            "refresh_token": "existing-refresh-token",
            "portal": "administrator",
            "position": "CTO",
        },
    )

    assert response.status_code == expected_status
    assert response.json()["error"]["code"] == expected_code
    assert "private upstream text" not in response.text
    assert "stage=session_refresh_validation outcome=failure" in caplog.text
    assert f"http_status={expected_status if expected_status < 500 else 503}" in caplog.text
    assert "private upstream text" not in caplog.text


@pytest.mark.parametrize(
    ("failure_phase", "expected_phase"),
    [
        ("resolve", "resolve_admin_id"),
        ("profile", "read_profile"),
    ],
)
def test_admin_login_logs_safe_verification_phase(
    monkeypatch,
    caplog,
    failure_phase,
    expected_phase,
):
    user_id = "20000000-0000-0000-0000-000000000001"
    private_nynsa_id = "NYN-2345-ABCD"
    private_password = "private-password"
    private_email = "private@example.com"
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.4")

    class FakeSystemRepository:
        async def resolve_platform_admin_email(self, nynsa_id):
            if failure_phase == "resolve":
                raise platform_app.RepositoryError("private upstream text", 503)
            return private_email

    class FakeRepository:
        async def is_active_session(self, session_id, subject):
            return True

        async def get_profile(self):
            if failure_phase == "profile":
                raise platform_app.RepositoryError("private upstream text", 503)
            return {"id": user_id, "disabled": False}

        async def get_platform_admin(self, subject):
            return {"user_id": subject, "is_active": True, "position": "CTO"}

    async def no_rate_limit(*args):
        return False

    async def sign_in(email, password, client_ip):
        assert email == private_email
        assert password == private_password
        return {"access_token": "private-access-token", "refresh_token": "private-refresh-token"}

    async def verify_token(token, client_ip=None):
        return {"sub": user_id, "session_id": "test-session", "aal": "aal1"}

    async def sign_out(session, client_ip):
        return None

    monkeypatch.setattr(platform_app, "check_signin_rate_limit", no_rate_limit)
    monkeypatch.setattr(platform_app, "system_repository", lambda: FakeSystemRepository())
    monkeypatch.setattr(platform_app, "platform_repository", lambda authorization: FakeRepository())
    monkeypatch.setattr(platform_app.supabase_auth, "sign_in_with_password", sign_in)
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify_token)
    monkeypatch.setattr(platform_app, "sign_out_unreleased_session", sign_out)

    response = client.post(
        "/api/v1/auth/admin/login",
        json={"nynsa_id": private_nynsa_id, "password": private_password},
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AUTHORIZATION_UNAVAILABLE"
    assert expected_phase in caplog.text
    assert "RepositoryError" in caplog.text
    assert "upstream_status=503" in caplog.text
    assert private_nynsa_id not in caplog.text
    assert private_password not in caplog.text
    assert private_email not in caplog.text
    assert "private upstream text" not in caplog.text
    assert "private-access-token" not in caplog.text


@pytest.mark.parametrize(
    ("admin", "memberships", "expected"),
    [
        ({"is_active": True}, [], True),
        (
            None,
            [{
                "status": "ACTIVE",
                "role_key": "owner",
                "business": {"status": "ACTIVE"},
                "branch_assignments": [],
            }],
            True,
        ),
        (
            None,
            [{
                "status": "ACTIVE",
                "role_key": "member",
                "business": {"status": "ACTIVE"},
                "branch_assignments": [{
                    "role_key": "manager",
                    "status": "ACTIVE",
                    "branch": {"status": "ACTIVE"},
                }],
            }],
            True,
        ),
        (
            None,
            [{
                "status": "ACTIVE",
                "role_key": "member",
                "business": {"status": "ACTIVE"},
                "branch_assignments": [{
                    "role_key": "staff",
                    "status": "ACTIVE",
                    "branch": {"status": "ACTIVE"},
                }],
            }],
            False,
        ),
        ({"is_active": False}, [], False),
    ],
)
def test_mfa_requirement_is_limited_to_admins_owners_and_managers(
    admin,
    memberships,
    expected,
):
    class FakeRepository:
        async def get_platform_admin(self, user_id):
            return admin

        async def list_memberships(self):
            return memberships

    assert asyncio.run(user_requires_mfa(FakeRepository(), "user-id")) is expected


def test_totp_enrollment_requires_privileged_role_and_returns_verified_session(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000002"
    factor_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.4")

    class FakeRepository:
        async def get_profile(self):
            return {"id": user_id, "disabled": False}

    enrolled = []
    is_privileged = [False]

    async def verify_token(token, client_ip=None):
        return {"sub": user_id, "aal": "aal2" if token == "verified-access" else "aal1"}

    async def enroll(token, client_ip):
        enrolled.append(token)
        return {
            "factor_id": factor_id,
            "qr_code": "data:image/svg+xml;utf-8,<svg/>",
            "secret": "manual-secret",
        }

    async def eligible(repository, subject):
        return subject == user_id and is_privileged[0]

    async def audit_event(*args, **kwargs):
        return None

    async def not_rate_limited(*args):
        return False

    async def challenge(*args):
        return "challenge-id"

    async def verify_factor(*args):
        return {"access_token": "verified-access", "refresh_token": "verified-refresh"}

    monkeypatch.setattr(platform_app, "platform_repository", lambda authorization: FakeRepository())
    monkeypatch.setattr(platform_app, "user_requires_mfa", eligible)
    monkeypatch.setattr(platform_app, "check_signin_rate_limit", not_rate_limited)
    monkeypatch.setattr(platform_app, "record_auth_event", audit_event)
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify_token)
    monkeypatch.setattr(platform_app.supabase_auth, "enroll_totp", enroll)
    monkeypatch.setattr(platform_app.supabase_auth, "challenge_mfa", challenge)
    monkeypatch.setattr(platform_app.supabase_auth, "verify_mfa", verify_factor)
    app.dependency_overrides[platform_app.identity_from_header] = lambda: user_id
    try:
        denied = client.post(
            "/api/v1/auth/mfa/enroll",
            headers={"Authorization": "Bearer setup-access"},
        )
        assert denied.status_code == 403
        assert enrolled == []

        is_privileged[0] = True
        allowed = client.post(
            "/api/v1/auth/mfa/enroll",
            headers={"Authorization": "Bearer setup-access"},
        )
        assert allowed.status_code == 200
        assert allowed.json()["factor_id"] == factor_id

        verified = client.post(
            "/api/v1/auth/mfa/verify-enrollment",
            headers={"Authorization": "Bearer setup-access"},
            json={"factor_id": factor_id, "code": "123456"},
        )
        assert verified.status_code == 200
        assert verified.json() == {
            "access_token": "verified-access",
            "refresh_token": "verified-refresh",
        }
    finally:
        app.dependency_overrides.pop(platform_app.identity_from_header, None)


def test_production_rejects_development_user_header():
    previous_environment = settings.app_env
    try:
        settings.app_env = "production"
        register = client.post("/api/v1/users/register", json={
            "email": "production-test@example.com",
            "display_name": "Production Test",
        })
        denied = client.get(
            "/api/v1/workspaces",
            headers={"X-User-ID": "10000000-0000-0000-0000-000000000001"},
        )
        assert register.status_code == 403
        assert denied.status_code == 401
    finally:
        settings.app_env = previous_environment


def test_admin_portal_cannot_bypass_supabase_with_development_identity():
    previous_environment = settings.app_env
    try:
        settings.app_env = "development"
        register = client.post("/api/v1/users/register", json={
            "email": "admin@example.com",
            "display_name": "NYNSA Admin",
        })
        from backend.app import store
        store.set_platform_admin(register.json()["id"], "CTO")

        response = client.post("/api/v1/auth/admin/login", json={
            "email": "admin@example.com",
            "position": "CTO",
            "password": "DevelopmentOnly1!",
        })
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTH_INVALID"
    finally:
        settings.app_env = previous_environment


def test_business_signin_requires_password_validation_by_supabase():
    previous_environment = settings.app_env
    try:
        settings.app_env = "development"
        client.post("/api/v1/users/register", json={
            "email": "portal-owner@example.com",
            "display_name": "Portal Owner",
        })
        response = client.post("/api/v1/auth/business/login", json={
            "business_id": "0001000001",
            "business_name": "Portal Fashion House",
            "position": "owner",
            "login_id": "portal-owner@example.com",
            "password": "DevelopmentOnly1!",
        })
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "SUPABASE_NOT_CONFIGURED"
        staff_response = client.post("/api/v1/auth/business/login", json={
            "business_name": "Portal Fashion House",
            "position": "staff",
            "login_id": "0012000001",
            "password": "DevelopmentOnly1!",
        })
        assert staff_response.status_code == 503
        assert staff_response.json()["error"]["code"] == "SUPABASE_NOT_CONFIGURED"
    finally:
        settings.app_env = previous_environment


def test_business_membership_match_uses_normalized_names_and_branch_role():
    from backend.app import matching_business_membership

    memberships = [{
        "status": "ACTIVE",
        "role_key": "staff",
        "staff_id": "0012000001",
        "business": {
            "id": "business-id",
            "business_uid": "0012000042",
            "display_name": "  Example  Business ",
            "status": "ACTIVE",
            "subscription": {"state": "ACTIVE"},
            "branches": [],
        },
        "branch_assignments": [{
            "role_key": "manager",
            "status": "ACTIVE",
            "branch": {"id": "branch-id", "name": "Main", "status": "ACTIVE"},
        }, {
            "role_key": "staff",
            "status": "ACTIVE",
            "branch": {"id": "branch-id", "name": "Main", "status": "ACTIVE"},
        }],
    }]
    result = matching_business_membership(
        memberships,
        "0012000042",
        "example business",
        "manager",
    )
    assert result is not None
    assert result[2][0]["id"] == "branch-id"
    assert matching_business_membership(
        memberships,
        "0012000042",
        "example business",
        "staff",
    ) is not None
    assert matching_business_membership(
        memberships,
        None,
        "example business",
        "staff",
    ) is not None

    duplicate_business = {
        **memberships[0],
        "staff_id": "0013000001",
        "business": {
            **memberships[0]["business"],
            "id": "another-business-id",
            "business_uid": "0013000042",
        },
    }
    assert matching_business_membership(
        [memberships[0], duplicate_business],
        None,
        "example business",
        "staff",
    ) is None
    assert matching_business_membership(
        [memberships[0], duplicate_business],
        None,
        "example business",
        "staff",
        "0012000001",
    ) is not None


def test_business_login_requires_uid_for_admin_roles_but_not_staff():
    staff_login = BusinessLoginRequest(
        business_name="Example Business",
        position="staff",
        login_id="0012000001",
        password="StrongPass1!",
    )
    assert staff_login.business_id is None

    for role in ("owner", "manager"):
        with pytest.raises(ValidationError):
            BusinessLoginRequest(
                business_name="Example Business",
                position=role,
                login_id="owner@example.com",
                password="StrongPass1!",
            )


def test_client_ip_uses_forwarded_header_only_for_configured_proxy():
    from starlette.requests import Request
    from backend.app import request_ip

    def make_request(peer_ip: str) -> Request:
        return Request({
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [(b"x-forwarded-for", b"198.51.100.24, 10.0.0.1")],
            "client": (peer_ip, 12345),
            "server": ("testserver", 80),
        })

    previous_proxies = settings.trusted_proxy_ips
    try:
        settings.trusted_proxy_ips = "10.0.0.0/8"
        assert request_ip(make_request("192.0.2.10")) == "192.0.2.10"
        assert request_ip(make_request("10.0.0.2")) == "198.51.100.24"
    finally:
        settings.trusted_proxy_ips = previous_proxies


def test_owner_invitation_is_hashed_expiring_and_single_use():
    owner = client.post("/api/v1/users/register", json={
        "email": "invite-owner@example.com",
        "display_name": "Invite Owner",
    }).json()
    settings.app_env = "development"
    settings.platform_admin_user_ids = owner["id"]
    headers = {"X-User-ID": owner["id"]}
    application = client.post(
        "/api/v1/applications",
        headers=headers,
        json={"business_name": "Invite House"},
    ).json()
    client.post(
        f"/api/v1/applications/{application['id']}/approve",
        headers=headers,
    )
    business_id = client.get("/api/v1/workspaces", headers=headers).json()["workspaces"][0]["business"]["id"]

    invitation = client.post(
        f"/api/v1/business/{business_id}/invitations",
        headers=headers,
        json={
            "employee_name": "Ama Mensah",
            "email": "ama@example.com",
            "username": "ama.accounts",
            "role_key": "accountant",
        },
    )
    assert invitation.status_code == 201
    invitation_body = invitation.json()
    assert "invitation_token" in invitation_body
    assert "token_hash" not in invitation_body
    assert invitation_body["status"] == "PENDING"

    employee = client.post("/api/v1/users/register", json={
        "email": "ama@example.com",
        "display_name": "Ama Mensah",
    }).json()
    employee_headers = {"X-User-ID": employee["id"]}
    accepted = client.post(
        "/api/v1/invitations/accept",
        params={"invitation_token": invitation_body["invitation_token"]},
        headers=employee_headers,
    )
    repeated = client.post(
        "/api/v1/invitations/accept",
        params={"invitation_token": invitation_body["invitation_token"]},
        headers=employee_headers,
    )
    assert accepted.status_code == 200
    assert repeated.status_code == 409


def test_retailos_adapter_is_not_claimed_connected_in_development():
    register = client.post("/api/v1/users/register", json={
        "email": "retail-integration@example.com",
        "display_name": "Retail Integration",
    }).json()
    response = client.get(
        "/api/v1/retail/products",
        headers={"X-User-ID": register["id"], "X-Business-ID": "unknown"},
    )
    assert response.status_code in (400, 403, 501)


def test_login_page_contains_working_control_contract():
    html = Path("frontend/index.html").read_text(encoding="utf-8")
    javascript = Path("frontend/app.js").read_text(encoding="utf-8")
    stylesheet = Path("frontend/styles.css").read_text(encoding="utf-8")
    required_ids = [
        "username-login-form",
        "recovery-choice",
        "forgot-username-form",
        "account-recovery-link",
        "administrator-setup-link",
        "privacy-security",
        "need-assistance",
        "support-dialog",
        "workspace-signout",
        "admin-communications-nav",
    ]
    for element_id in required_ids:
        assert f'id="{element_id}"' in html
    assert "event.preventEvent" not in javascript
    assert 'grid-template-columns: 48% 52%' in Path("frontend/styles.css").read_text(encoding="utf-8")
    assert 'id="username-login-form" class="login-form" method="post">' in html
    assert 'id="forgot-password-form" class="login-form" method="post" hidden' in html
    assert 'id="password-change-form" class="login-form" method="post" hidden' in html
    assert 'id="recovery-form" method="post"' in html
    assert 'id="mfa-enrollment-form" method="post"' in html
    assert 'id="admin-announcement-form" method="post"' in javascript
    assert 'href="/admin-setup.html"' in html
    assert "administrator-bootstrap-form" not in html
    assert "bootstrap_key" not in html
    assert 'class="mfa-field" hidden' in html
    assert "nynsa.tech" not in html
    assert "nynsatech.com" not in html
    assert "support@nynsa.tech" not in javascript
    assert "Support requests are not connected in this portal yet." in html
    assert "button { transition: opacity 140ms ease; }" in stylesheet
    assert "button:active:not(:disabled) { opacity: .82; }" in stylesheet
    assert 'recoveryParams.get("type") === "recovery"' in javascript
    assert "window.history.replaceState(" in javascript
    assert 'Authorization": `Bearer ${state.recoveryToken}`' in javascript


def test_admin_setup_page_explains_invitation_only_flow():
    html = Path("frontend/admin-setup.html").read_text(encoding="utf-8")
    javascript = Path("frontend/admin-setup.js").read_text(encoding="utf-8")

    assert 'id="admin-bootstrap-form" class="login-form" method="post"' in html
    assert 'name="username" autocomplete="username"' in Path("frontend/admin-setup.html").read_text(encoding="utf-8")
    assert "This is not public registration." in html
    assert "NYNSA invited you directly" in html
    assert "One-time setup code provided by NYNSA" in html
    assert "23.75%" not in html
    assert 'src="/assets/admin-setup.js"' in html
    assert 'name="confirm_password"' in html
    assert 'id="admin-bootstrap-password" name="password" type="password" autocomplete="new-password" required minlength="8" maxlength="128" disabled' in html
    assert 'id="admin-bootstrap-confirm-password" name="confirm_password" type="password" autocomplete="new-password" required minlength="8" maxlength="128" disabled' in html
    assert html.count('class="password-toggle"') == 2
    assert "Use at least 8 characters" in html
    assert "Use this same password with your NYNSA ID to sign in after setup" in html
    assert 'button.dataset.passwordInput' in javascript
    assert 'id="admin-created-id"' in html
    assert 'fetch("/api/v1/admin/bootstrap/status")' in javascript
    assert 'fetch("/api/v1/admin/bootstrap"' in javascript
    assert "confirm_password: values.confirm_password" in javascript


def test_admin_login_page_uses_nynsa_id_and_separate_recovery():
    html = Path("frontend/admin-login.html").read_text(encoding="utf-8")
    javascript = Path("frontend/admin-login.js").read_text(encoding="utf-8")
    app_javascript = Path("frontend/app.js").read_text(encoding="utf-8")

    assert 'name="nynsa_id"' in html
    assert 'name="email"' not in html.split('<form id="admin-login-form"', 1)[1].split("</form>", 1)[0]
    assert 'id="admin-mfa-field"' not in html
    assert 'src="/assets/admin-login.js"' in html
    assert 'fetch("/api/v1/auth/admin/login"' in javascript
    assert 'body.portal !== "administrator"' in javascript
    assert 'administratorDestinations[body.position] !== body.destination' in javascript
    assert 'window.location.assign("/")' in javascript
    assert "mfa_enrollment_required" not in javascript
    assert "nynsa-admin-mfa-enrollment" not in app_javascript
    assert '"/api/v1/auth/admin/id-recovery/verify-link"' in javascript
    assert '"/api/v1/auth/recover"' in javascript


def test_admin_id_login_rejects_email_and_position_contract():
    response = client.post("/api/v1/auth/admin/login", json={
        "email": "admin@example.com",
        "position": "CTO",
        "password": "StrongPass1!",
    })

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_INVALID"


def test_admin_id_recovery_returns_id_only_after_verified_email_code(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000041"
    signed_out = []
    events = []
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.41")

    class FakeRepository:
        async def get_platform_admin_nynsa_id_for_user(self, subject):
            assert subject == user_id
            return "NYN-2345-ABCD"

    async def no_rate_limit(*args):
        return False

    async def verify_email_otp(email, code, client_ip):
        assert email == "admin@example.com"
        assert code == "123456"
        return {"access_token": "temporary-recovery-session"}

    async def verify_access_token(token, client_ip):
        assert token == "temporary-recovery-session"
        return {
            "sub": user_id,
            "email": "admin@example.com",
            "amr": [{"method": "otp"}],
        }

    async def sign_out(token, client_ip):
        signed_out.append(token)

    async def record_event(*args, **kwargs):
        events.append((args, kwargs))

    monkeypatch.setattr(platform_app, "check_signin_rate_limit", no_rate_limit)
    monkeypatch.setattr(platform_app, "system_repository", lambda: FakeRepository())
    monkeypatch.setattr(platform_app.supabase_auth, "verify_email_otp", verify_email_otp)
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify_access_token)
    monkeypatch.setattr(platform_app.supabase_auth, "sign_out_locally", sign_out)
    monkeypatch.setattr(platform_app, "record_auth_event", record_event)

    response = client.post("/api/v1/auth/admin/id-recovery/verify", json={
        "email": "admin@example.com",
        "code": "123456",
    })

    assert response.status_code == 200
    assert response.json() == {"nynsa_id": "NYN-2345-ABCD"}
    assert signed_out == ["temporary-recovery-session"]
    assert events[0][0][4] == "authentication.admin_id_recovery_completed"

    async def failed_sign_out(token, client_ip):
        raise platform_app.AuthenticationError("temporary session could not be revoked")

    monkeypatch.setattr(platform_app.supabase_auth, "sign_out_locally", failed_sign_out)
    revoke_failure = client.post("/api/v1/auth/admin/id-recovery/verify", json={
        "email": "admin@example.com",
        "code": "123456",
    })
    assert revoke_failure.status_code == 503
    assert "nynsa_id" not in revoke_failure.json()


def test_admin_id_recovery_link_requires_email_otp_and_revokes_session(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000042"
    signed_out = []
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.42")

    class FakeRepository:
        async def get_platform_admin_nynsa_id_for_user(self, subject):
            assert subject == user_id
            return "NYN-2345-ABCD"

    async def verify_access_token(token, client_ip):
        return {"sub": user_id, "email": "admin@example.com", "amr": [{"method": "otp"}]}

    async def sign_out(token, client_ip):
        signed_out.append(token)

    async def no_rate_limit(*args):
        return False

    async def no_audit(*args, **kwargs):
        return None

    monkeypatch.setattr(platform_app, "system_repository", lambda: FakeRepository())
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify_access_token)
    monkeypatch.setattr(platform_app.supabase_auth, "sign_out_locally", sign_out)
    monkeypatch.setattr(platform_app, "check_signin_rate_limit", no_rate_limit)
    monkeypatch.setattr(platform_app, "record_auth_event", no_audit)

    response = client.post(
        "/api/v1/auth/admin/id-recovery/verify-link",
        json={"access_token": "temporary-recovery-token"},
    )

    assert response.status_code == 200
    assert response.json() == {"nynsa_id": "NYN-2345-ABCD"}
    assert signed_out == ["temporary-recovery-token"]


def test_password_recovery_accepts_email_otp_token_and_rejects_password_session(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000020"
    updates = []
    completed = []
    events = []

    class FakeRepository:
        async def get_profile(self):
            return {"id": user_id, "disabled": False, "must_change_password": False}

        async def get_platform_admin(self, subject):
            assert subject == user_id
            return None

    class FakeSystemRepository:
        async def complete_password_change(self, subject):
            completed.append(subject)

    async def verify_access_token(token, client_ip):
        return {
            "sub": (
                user_id
                if token != "mismatch"
                else "30000000-0000-0000-0000-000000000030"
            ),
            "aal": "aal1",
            "amr": [{"method": token}],
        }

    async def update_password(token, password, client_ip):
        updates.append((token, password))

    async def record_event(*args, **kwargs):
        events.append((args, kwargs))

    monkeypatch.setattr(platform_app.settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(platform_app.settings, "supabase_anon_key", "publishable")
    monkeypatch.setattr(platform_app.settings, "supabase_secret_key", "server-secret")
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify_access_token)
    monkeypatch.setattr(platform_app.supabase_auth, "update_password", update_password)
    monkeypatch.setattr(platform_app, "platform_repository", lambda _: FakeRepository())
    monkeypatch.setattr(platform_app, "system_repository", lambda: FakeSystemRepository())
    monkeypatch.setattr(platform_app, "record_auth_event", record_event)
    monkeypatch.setattr(platform_app, "request_ip", lambda _: "203.0.113.20")
    platform_app.app.dependency_overrides[platform_app.identity_from_header] = lambda: user_id

    try:
        response = client.post(
            "/api/v1/auth/reset-password",
            headers={"Authorization": "Bearer otp"},
            json={"password": "ChangedPassword1!"},
        )
        denied = client.post(
            "/api/v1/auth/reset-password",
            headers={"Authorization": "Bearer password"},
            json={"password": "ChangedPassword2!"},
        )
        mismatched_subject = client.post(
            "/api/v1/auth/reset-password",
            headers={"Authorization": "Bearer mismatch"},
            json={"password": "ChangedPassword3!"},
        )
    finally:
        platform_app.app.dependency_overrides.pop(platform_app.identity_from_header, None)

    assert response.status_code == 200
    assert response.json() == {"status": "password_updated"}
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "MFA_REQUIRED"
    assert mismatched_subject.status_code == 401
    assert updates == [("otp", "ChangedPassword1!")]
    assert completed == [user_id]


def test_admin_can_change_password_without_mfa(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000021"
    updates = []
    profile = {"disabled": False}

    class FakeRepository:
        async def get_profile(self):
            return {
                "id": user_id,
                "disabled": profile["disabled"],
                "must_change_password": False,
            }

        async def get_platform_admin(self, subject):
            assert subject == user_id
            return {"is_active": True, "position": "CTO"}

    class FakeSystemRepository:
        async def complete_password_change(self, subject):
            assert subject == user_id

    async def verify_access_token(token, client_ip):
        return {"sub": user_id, "aal": "aal1"}

    async def update_password(token, password, client_ip):
        updates.append((token, password))

    async def record_event(*args, **kwargs):
        return None

    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-secret")
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.4")
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify_access_token)
    monkeypatch.setattr(platform_app.supabase_auth, "update_password", update_password)
    monkeypatch.setattr(platform_app, "platform_repository", lambda _: FakeRepository())
    monkeypatch.setattr(platform_app, "system_repository", lambda: FakeSystemRepository())
    monkeypatch.setattr(platform_app, "record_auth_event", record_event)
    platform_app.app.dependency_overrides[platform_app.identity_from_header] = lambda: user_id

    try:
        response = client.post(
            "/api/v1/auth/reset-password",
            headers={"Authorization": "Bearer administrator-access-token"},
            json={"password": "ChangedPassword4!"},
        )
        profile["disabled"] = True
        suspended_response = client.post(
            "/api/v1/auth/reset-password",
            headers={"Authorization": "Bearer administrator-access-token"},
            json={"password": "ChangedPassword5!"},
        )
    finally:
        platform_app.app.dependency_overrides.pop(platform_app.identity_from_header, None)

    assert response.status_code == 200
    assert response.json() == {"status": "password_updated"}
    assert suspended_response.status_code == 403
    assert suspended_response.json()["error"]["code"] == "ACCOUNT_SUSPENDED"
    assert updates == [("administrator-access-token", "ChangedPassword4!")]


def _configure_admin_bootstrap(monkeypatch, bootstrap_secret="test-bootstrap-secret-with-at-least-32-chars"):
    monkeypatch.setattr(settings, "supabase_url", "https://database.example")
    monkeypatch.setattr(settings, "supabase_anon_key", "test-publishable")
    monkeypatch.setattr(settings, "supabase_secret_key", "test-server-secret")
    monkeypatch.setattr(
        settings,
        "platform_admin_bootstrap_secret",
        bootstrap_secret,
    )
    monkeypatch.setattr(platform_app, "request_ip", lambda request: "203.0.113.8")

    async def not_rate_limited(*args):
        return False

    monkeypatch.setattr(platform_app, "check_signin_rate_limit", not_rate_limited)


def _admin_bootstrap_payload(**overrides):
    password = overrides.get("password", "TemporaryPassword1!")
    return {
        "email": " CTO@example.com ",
        "username": "chief-tech",
        "display_name": "  Chief Technology Officer  ",
        "position": "CTO",
        "password": password,
        "confirm_password": overrides.get("confirm_password", password),
        "bootstrap_key": "test-bootstrap-secret-with-at-least-32-chars",
        **overrides,
    }


def test_admin_bootstrap_validation_returns_safe_guidance():
    payload = _admin_bootstrap_payload(password="lowercasepassword123")

    response = client.post("/api/v1/admin/bootstrap", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "ADMIN_BOOTSTRAP_INVALID"
    assert "8-128 characters" in response.json()["error"]["message"]
    assert "username" in response.json()["error"]["message"]
    assert "both passwords match" in response.json()["error"]["message"]
    assert payload["password"] not in response.text
    assert payload["bootstrap_key"] not in response.text


def test_admin_bootstrap_rejects_passwords_shorter_than_eight_characters():
    payload = _admin_bootstrap_payload(password="Aa1!bcd")

    response = client.post("/api/v1/admin/bootstrap", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "ADMIN_BOOTSTRAP_INVALID"
    assert payload["password"] not in response.text


def test_admin_bootstrap_wrong_code_is_audited_and_does_not_create_user(monkeypatch):
    _configure_admin_bootstrap(monkeypatch)
    events = []

    async def record_event(*args, **kwargs):
        events.append((args, kwargs))

    async def unexpected_create(*args, **kwargs):
        pytest.fail("Supabase Auth must not be called with an invalid setup code")

    monkeypatch.setattr(platform_app, "record_auth_event", record_event)
    monkeypatch.setattr(platform_app.supabase_auth, "create_user", unexpected_create)

    response = client.post(
        "/api/v1/admin/bootstrap",
        json=_admin_bootstrap_payload(bootstrap_key="wrong-code-but-long-enough-for-validation"),
    )

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Those details don’t match."
    assert events[0][0][3:5] == ("FAILURE", "authentication.admin_bootstrap_failed")


def test_admin_bootstrap_creates_one_role_without_returning_a_session(monkeypatch):
    _configure_admin_bootstrap(monkeypatch)
    user_id = "20000000-0000-0000-0000-000000000010"
    created_users = []
    registrations = []

    class FakeRepository:
        async def get_platform_admin_bootstrap_status(self):
            return {
                "state": "OPEN",
                "available_positions": ["CEO", "CTO"],
            }

        async def register_platform_admin(self, payload):
            registrations.append(payload)
            return {
                "ok": True,
                "user_id": user_id,
                "position": "CTO",
                "revenue_share_bps": 2375,
                "nynsa_id": "NYN-2345-ABCD",
            }

    async def create_user(email, password, display_name):
        created_users.append((email, password, display_name))
        return user_id

    monkeypatch.setattr(platform_app, "system_repository", lambda: FakeRepository())
    monkeypatch.setattr(platform_app.supabase_auth, "create_user", create_user)

    response = client.post(
        "/api/v1/admin/bootstrap",
        json=_admin_bootstrap_payload(password="Aa1!bcde"),
    )

    assert response.status_code == 201
    assert response.json() == {
        "status": "created",
        "nynsa_id": "NYN-2345-ABCD",
        "position": "CTO",
        "revenue_share_bps": 2375,
    }
    assert created_users == [(
        "cto@example.com",
        "Aa1!bcde",
        "Chief Technology Officer",
    )]
    assert registrations[0]["p_user_id"] == user_id
    assert registrations[0]["p_position"] == "CTO"
    assert registrations[0]["p_username"] == "chief-tech"
    assert "p_password" not in registrations[0]
    assert "p_bootstrap_key" not in registrations[0]
    assert "access_token" not in response.json()
    assert "refresh_token" not in response.json()


def test_admin_bootstrap_removes_auth_user_when_database_claim_loses_race(monkeypatch):
    _configure_admin_bootstrap(monkeypatch)
    user_id = "20000000-0000-0000-0000-000000000011"
    deleted_users = []
    audited = []

    class FakeRepository:
        async def get_platform_admin_bootstrap_status(self):
            return {"state": "OPEN", "available_positions": ["CTO"]}

        async def register_platform_admin(self, payload):
            return {"ok": False, "code": "POSITION_FILLED"}

    async def create_user(*args):
        return user_id

    async def delete_user(value):
        deleted_users.append(value)

    async def record_event(*args, **kwargs):
        audited.append(kwargs)

    monkeypatch.setattr(platform_app, "system_repository", lambda: FakeRepository())
    monkeypatch.setattr(platform_app.supabase_auth, "create_user", create_user)
    monkeypatch.setattr(platform_app.supabase_auth, "delete_user", delete_user)
    monkeypatch.setattr(platform_app, "record_auth_event", record_event)

    response = client.post("/api/v1/admin/bootstrap", json=_admin_bootstrap_payload())

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ADMIN_POSITION_FILLED"
    assert deleted_users == [user_id]
    assert audited[0]["metadata"]["reason"] == "POSITION_FILLED"


def test_admin_bootstrap_is_closed_when_server_secret_is_not_configured(monkeypatch):
    _configure_admin_bootstrap(monkeypatch, bootstrap_secret="")

    response = client.post("/api/v1/admin/bootstrap", json=_admin_bootstrap_payload())

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ADMIN_BOOTSTRAP_UNAVAILABLE"


def test_admin_dashboard_uses_the_user_scoped_database_repository(monkeypatch):
    user = client.post("/api/v1/users/register", json={
        "email": "dashboard-admin@example.com",
        "display_name": "Dashboard Admin",
    }).json()
    _configure_admin_bootstrap(monkeypatch)
    monkeypatch.setattr(settings, "app_env", "development")

    class FakeRepository:
        async def get_platform_admin_dashboard(self):
            return {
                "position": "CTO",
                "nynsa_id": "NYN-2345-ABCD",
                "revenue_share_bps": 2375,
                "revenue": [],
                "metrics": {"sign_in_failures_24h": 0},
            }

    monkeypatch.setattr(
        platform_app,
        "platform_repository",
        lambda authorization: FakeRepository(),
    )
    response = client.get(
        "/api/v1/admin/dashboard",
        headers={"X-User-ID": user["id"]},
    )

    assert response.status_code == 200
    assert response.json()["position"] == "CTO"
    assert response.json()["nynsa_id"] == "NYN-2345-ABCD"
    assert response.json()["revenue"] == []


@pytest.mark.parametrize(
    ("upstream_status", "expected_status"),
    [(400, 403), (403, 403), (503, 503)],
)
def test_admin_dashboard_distinguishes_denial_from_service_failure(
    monkeypatch,
    upstream_status,
    expected_status,
):
    user = client.post("/api/v1/users/register", json={
        "email": f"dashboard-denied-{upstream_status}@example.com",
        "display_name": "Business User",
    }).json()
    _configure_admin_bootstrap(monkeypatch)
    monkeypatch.setattr(settings, "app_env", "development")

    class FakeRepository:
        async def get_platform_admin_dashboard(self):
            raise platform_app.RepositoryError("private database response", upstream_status)

    monkeypatch.setattr(
        platform_app,
        "platform_repository",
        lambda authorization: FakeRepository(),
    )
    response = client.get(
        "/api/v1/admin/dashboard",
        headers={"X-User-ID": user["id"]},
    )

    assert response.status_code == expected_status
    assert "private database response" not in response.text


def test_admin_profile_update_normalizes_values_and_audits_success(monkeypatch):
    user = client.post("/api/v1/users/register", json={
        "email": "profile-admin@example.com",
        "display_name": "Profile Admin",
    }).json()
    _configure_admin_bootstrap(monkeypatch)
    monkeypatch.setattr(settings, "app_env", "development")
    updates = []
    events = []

    class FakeRepository:
        async def update_platform_admin_profile(self, payload):
            updates.append(payload)
            return {"ok": True, **payload}

    async def record_event(*args, **kwargs):
        events.append((args, kwargs))

    monkeypatch.setattr(
        platform_app,
        "platform_repository",
        lambda authorization: FakeRepository(),
    )
    monkeypatch.setattr(platform_app, "record_auth_event", record_event)

    response = client.patch(
        "/api/v1/admin/profile",
        headers={"X-User-ID": user["id"]},
        json={"display_name": "  Chief   Technology Officer ", "username": "Chief.Tech"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "display_name": "Chief Technology Officer",
        "username": "chief.tech",
    }
    assert updates == [{
        "display_name": "Chief Technology Officer",
        "username": "chief.tech",
    }]
    assert events[0][0][4] == "authentication.admin_profile_updated"


def test_admin_recovery_email_update_requires_mfa_and_requests_supabase_confirmation(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000020"
    _configure_admin_bootstrap(monkeypatch)
    monkeypatch.setattr(settings, "app_env", "development")
    updates = []
    events = []

    class FakeRepository:
        async def get_profile(self):
            return {"disabled": False, "must_change_password": False}

        async def get_platform_admin(self, subject):
            assert subject == user_id
            return {"is_active": True}

    async def verify_token(token, client_ip):
        assert token == "test-access-token"
        return {"sub": user_id, "aal": "aal2"}

    async def update_email(token, email, client_ip):
        updates.append((token, email, client_ip))

    async def record_event(*args, **kwargs):
        events.append((args, kwargs))

    monkeypatch.setattr(
        platform_app,
        "platform_repository",
        lambda authorization: FakeRepository(),
    )
    monkeypatch.setattr(platform_app.supabase_auth, "verify_access_token", verify_token)
    monkeypatch.setattr(platform_app.supabase_auth, "update_email", update_email)
    monkeypatch.setattr(platform_app, "record_auth_event", record_event)
    platform_app.app.dependency_overrides[platform_app.identity_from_header] = lambda: user_id
    try:
        response = client.post(
            "/api/v1/admin/recovery-email",
            headers={"Authorization": "Bearer test-access-token"},
            json={"email": "  New.Recovery@Example.com "},
        )
    finally:
        platform_app.app.dependency_overrides.pop(platform_app.identity_from_header, None)

    assert response.status_code == 200
    assert response.json()["status"] == "verification_required"
    assert updates == [("test-access-token", "new.recovery@example.com", "203.0.113.8")]
    assert events[0][0][4] == "authentication.admin_recovery_email_change_requested"


def test_admin_account_settings_contract_and_five_position_setup_gate():
    javascript = Path("frontend/app.js").read_text(encoding="utf-8")
    admin_login = Path("frontend/admin-login.js").read_text(encoding="utf-8")
    admin_setup = Path("frontend/admin-setup.js").read_text(encoding="utf-8")
    stylesheet = Path("frontend/styles.css").read_text(encoding="utf-8")

    assert "Your NYNSA ID:" in javascript
    assert "ADMIN_DASHBOARD_PREVIEWS" not in javascript
    assert "Illustrative mockup only." not in javascript
    assert "GHS 186,400" not in javascript
    for route in (
        "/api/v1/admin/work-items",
        "/api/v1/admin/campaign-metrics",
        "/api/v1/admin/financial-records",
        "/api/v1/admin/notifications",
        "/api/v1/admin/audit",
    ):
        assert route in javascript
    for position in ("CEO:", "CTO:", "COO:", "CFO:", '"Head of Marketing & Communications":'):
        assert position in javascript
    assert 'id="admin-profile-form"' in javascript
    assert 'id="admin-recovery-email-form"' in javascript
    assert 'id="admin-password-form"' in javascript
    assert '"/api/v1/admin/profile"' in javascript
    assert '"/api/v1/admin/recovery-email"' in javascript
    assert '"/api/v1/auth/reset-password"' in javascript
    assert "status.available_positions?.length === 0" in admin_login
    assert 'body.portal !== "administrator"' in admin_login
    assert 'sessionStorage.setItem("nynsa-portal", body.portal)' in admin_login
    assert "sessionFailureAction(error.status)" in javascript
    assert 'sessionStorage.setItem("nynsa-portal", state.portal)' in javascript
    assert 'sessionStorage.setItem("nynsa-position", state.position)' in javascript
    assert "sessionStorage.clear()" not in javascript
    assert 'window.location.replace("/admin-login.html?setup=complete")' in admin_setup
    assert ".admin-record-form" in stylesheet
    assert "admin-auth-secondary" in Path("frontend/admin-login.html").read_text(encoding="utf-8")
    assert ".admin-account-form" in stylesheet


def test_admin_work_item_creation_is_bound_to_database_position(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000041"
    _configure_admin_bootstrap(monkeypatch)
    monkeypatch.setattr(settings, "app_env", "development")
    writes = []

    class FakeRepository:
        async def get_platform_admin(self, subject):
            assert subject == user_id
            return {"is_active": True, "position": "CTO"}

        async def is_platform_position(self, position):
            return position == "CTO"

        async def create_platform_admin_work_item(self, payload):
            writes.append(payload)
            return {"id": "30000000-0000-0000-0000-000000000001", **payload}

    monkeypatch.setattr(
        platform_app,
        "platform_repository",
        lambda authorization: FakeRepository(),
    )
    platform_app.app.dependency_overrides[platform_app.identity_from_header] = lambda: user_id
    try:
        response = client.post(
            "/api/v1/admin/work-items",
            json={
                "department": "engineering",
                "item_type": " Milestone ",
                "title": "  API release  ",
                "description": "  Finish the API release. ",
                "parent_id": "30000000-0000-0000-0000-000000000002",
                "starts_at": "2026-12-30",
                "due_at": "2026-12-31",
            },
        )
        denied = client.post(
            "/api/v1/admin/work-items",
            json={
                "department": "operations",
                "item_type": "task",
                "title": "Unauthorized assignment",
            },
        )
    finally:
        platform_app.app.dependency_overrides.pop(platform_app.identity_from_header, None)

    assert response.status_code == 201
    assert response.json()["item"]["item_type"] == "milestone"
    assert response.json()["item"]["title"] == "API release"
    assert writes[0]["parent_id"] == "30000000-0000-0000-0000-000000000002"
    assert denied.status_code == 403
    assert len(writes) == 1


def test_admin_financial_records_are_cfo_writable_and_not_open_to_other_roles(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000042"
    _configure_admin_bootstrap(monkeypatch)
    monkeypatch.setattr(settings, "app_env", "development")
    role = {"position": "CFO"}
    writes = []

    class FakeRepository:
        async def get_platform_admin(self, subject):
            return {"is_active": True, "position": role["position"]}

        async def is_platform_position(self, position):
            return position == role["position"]

        async def create_platform_admin_financial_record(self, payload):
            writes.append(payload)
            return {"id": "30000000-0000-0000-0000-000000000003", **payload}

        async def list_platform_admin_financial_records(self):
            return []

    monkeypatch.setattr(
        platform_app,
        "platform_repository",
        lambda authorization: FakeRepository(),
    )
    platform_app.app.dependency_overrides[platform_app.identity_from_header] = lambda: user_id
    try:
        created = client.post(
            "/api/v1/admin/financial-records",
            json={
                "record_type": "expenditure",
                "title": "Hosting renewal",
                "amount": "1250.00",
                "currency": "ghs",
                "record_date": "2026-12-30",
            },
        )
        role["position"] = "CTO"
        denied = client.get("/api/v1/admin/financial-records")
    finally:
        platform_app.app.dependency_overrides.pop(platform_app.identity_from_header, None)

    assert created.status_code == 201
    assert created.json()["record"]["currency"] == "GHS"
    assert writes[0]["amount"] == "1250.00"
    assert denied.status_code == 403


def test_admin_notifications_require_ceo_and_validate_audience(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000043"
    _configure_admin_bootstrap(monkeypatch)
    monkeypatch.setattr(settings, "app_env", "development")
    role = {"position": "CEO"}
    writes = []

    class FakeRepository:
        async def get_platform_admin(self, subject):
            return {"is_active": True, "position": role["position"]}

        async def is_platform_position(self, position):
            return position == role["position"]

        async def create_platform_admin_notification(self, payload):
            writes.append(payload)
            return {"id": "30000000-0000-0000-0000-000000000004", **payload}

    monkeypatch.setattr(
        platform_app,
        "platform_repository",
        lambda authorization: FakeRepository(),
    )
    platform_app.app.dependency_overrides[platform_app.identity_from_header] = lambda: user_id
    try:
        created = client.post(
            "/api/v1/admin/notifications",
            json={
                "title": "Release notice",
                "body": "The new release is now available.",
                "audience_positions": ["CTO", "CTO", "COO"],
                "status": "published",
            },
        )
        role["position"] = "CTO"
        denied = client.post(
            "/api/v1/admin/notifications",
            json={
                "title": "Unauthorized notice",
                "body": "This should not be accepted.",
                "audience_positions": ["CEO"],
            },
        )
    finally:
        platform_app.app.dependency_overrides.pop(platform_app.identity_from_header, None)

    assert created.status_code == 201
    assert writes[0]["audience_positions"] == ["CTO", "COO"]
    assert denied.status_code == 403
    assert len(writes) == 1


def test_campaign_metrics_are_written_only_by_marketing(monkeypatch):
    user_id = "20000000-0000-0000-0000-000000000044"
    _configure_admin_bootstrap(monkeypatch)
    monkeypatch.setattr(settings, "app_env", "development")
    role = {"position": "Head of Marketing & Communications"}
    writes = []

    class FakeRepository:
        async def get_platform_admin(self, subject):
            return {"is_active": True, "position": role["position"]}

        async def is_platform_position(self, position):
            return position == role["position"]

        async def create_platform_admin_campaign_metric(self, payload):
            writes.append(payload)
            return {"id": "30000000-0000-0000-0000-000000000005", **payload}

    monkeypatch.setattr(
        platform_app,
        "platform_repository",
        lambda authorization: FakeRepository(),
    )
    platform_app.app.dependency_overrides[platform_app.identity_from_header] = lambda: user_id
    try:
        created = client.post(
            "/api/v1/admin/campaign-metrics",
            json={
                "campaign_id": "30000000-0000-0000-0000-000000000003",
                "metric_name": " Reach ",
                "metric_value": "1200",
                "unit": " people ",
                "measured_at": "2026-12-30",
                "source": " Verified report ",
            },
        )
        role["position"] = "CTO"
        denied = client.post(
            "/api/v1/admin/campaign-metrics",
            json={
                "campaign_id": "30000000-0000-0000-0000-000000000003",
                "metric_name": "Reach",
                "metric_value": "10",
                "unit": "people",
                "measured_at": "2026-12-30",
                "source": "Unauthorized report",
            },
        )
    finally:
        platform_app.app.dependency_overrides.pop(platform_app.identity_from_header, None)

    assert created.status_code == 201
    assert created.json()["metric"]["metric_name"] == "Reach"
    assert writes[0]["metric_value"] == "1200"
    assert denied.status_code == 403
    assert len(writes) == 1


def test_admin_work_item_model_rejects_cross_department_types_and_invalid_dates():
    with pytest.raises(ValidationError):
        platform_app.AdminWorkItemRequest(
            department="engineering",
            item_type="campaign",
            title="Campaign item",
        )
    with pytest.raises(ValidationError):
        platform_app.AdminWorkItemRequest(
            department="operations",
            item_type="task",
            title="Invalid dates",
            starts_at="2026-12-31",
            due_at="2026-12-30",
        )
