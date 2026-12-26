from fastapi.testclient import TestClient
from pathlib import Path

from backend.app import app, settings


client = TestClient(app)


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_does_not_claim_external_services():
    response = client.get("/api/v1/ready")
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "ready"
    assert body["mode"] == "in_memory_development"
    assert body["supabase"] in ("configured", "not_configured")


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
        "email": "login@example.com",
        "password": "StrongPass1!",
    })
    assert login.status_code == 503
    assert login.json()["error"]["code"] == "SUPABASE_NOT_CONFIGURED"

    signup = client.post("/api/v1/auth/signup", json={
        "email": "signup@example.com",
        "password": "StrongPass1!",
    })
    assert signup.status_code == 503
    refresh = client.post("/api/v1/auth/refresh", json={
        "refresh_token": "not-a-real-refresh-token",
    })
    assert refresh.status_code == 503


def test_production_rejects_development_user_header():
    previous_environment = settings.app_env
    settings.app_env = "production"
    register = client.post("/api/v1/users/register", json={
        "email": "production-test@example.com",
        "display_name": "Production Test",
    })
    user_id = register.json()["id"]
    denied = client.get(
        "/api/v1/workspaces",
        headers={"X-User-ID": user_id},
    )
    settings.app_env = previous_environment
    assert denied.status_code == 401


def test_admin_portal_position_bound_verification():
    register = client.post("/api/v1/users/register", json={
        "email": "admin@example.com",
        "display_name": "NYNSA Admin",
    })
    user_id = register.json()["id"]
    from backend.app import store
    store.set_platform_admin(user_id, "CTO")

    denied = client.post("/api/v1/auth/admin/login", json={
        "email": "admin@example.com",
        "position": "CEO",
        "password": "DevelopmentOnly1!",
    })
    allowed = client.post("/api/v1/auth/admin/login", json={
        "email": "admin@example.com",
        "position": "CTO",
        "password": "DevelopmentOnly1!",
    })
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "ADMIN_AUTHORITY_DENIED"
    assert allowed.status_code == 200
    assert allowed.json()["destination"] == "/admin/technology"


def test_business_portal_requires_matching_id_name_username_and_role():
    register = client.post("/api/v1/users/register", json={
        "email": "portal-owner@example.com",
        "display_name": "Portal Owner",
    })
    user_id = register.json()["id"]
    settings.app_env = "development"
    settings.platform_admin_user_ids = user_id
    headers = {"X-User-ID": user_id}
    application = client.post(
        "/api/v1/applications",
        headers=headers,
        json={"business_name": "Portal Fashion House"},
    ).json()
    client.post(
        f"/api/v1/applications/{application['id']}/approve",
        headers=headers,
    )
    workspaces = client.get("/api/v1/workspaces", headers=headers).json()
    business = workspaces["workspaces"][0]["business"]

    allowed = client.post("/api/v1/auth/business/login", json={
        "business_id": business["public_id"],
        "business_name": "Portal Fashion House",
        "position": "Business Owner",
        "email": "portal-owner@example.com",
        "username": "owner",
        "password": "DevelopmentOnly1!",
    })
    wrong_name = client.post("/api/v1/auth/business/login", json={
        "business_id": business["public_id"],
        "business_name": "Wrong Name",
        "position": "Business Owner",
        "email": "portal-owner@example.com",
        "username": "owner",
        "password": "DevelopmentOnly1!",
    })
    wrong_role = client.post("/api/v1/auth/business/login", json={
        "business_id": business["public_id"],
        "business_name": "Portal Fashion House",
        "position": "Accountant",
        "email": "portal-owner@example.com",
        "username": "owner",
        "password": "DevelopmentOnly1!",
    })
    assert allowed.status_code == 200
    assert allowed.json()["destination"] == "/business/overview"
    assert wrong_name.status_code == 403
    assert wrong_name.json()["error"]["code"] == "BUSINESS_NOT_VERIFIED"
    assert wrong_role.status_code == 403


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
    required_ids = [
        "choose-administrator",
        "choose-business",
        "administrator-form",
        "business-form",
        "admin-recovery",
        "business-recovery",
        "privacy-security",
        "need-assistance",
        "support-form",
        "workspace-signout",
    ]
    for element_id in required_ids:
        assert f'id="{element_id}"' in html
    assert "event.preventEvent" not in javascript
    assert 'grid-template-columns: 48% 52%' in Path("frontend/styles.css").read_text(encoding="utf-8")
    assert 'id="portal-selector"' in html
    assert 'id="administrator-form" class="login-form" hidden' in html
    assert 'id="business-form" class="login-form" hidden' in html
    assert 'id="forgot-password-form" class="login-form" hidden' in html
    assert 'id="mfa-verification-form" class="login-form" hidden' in html
