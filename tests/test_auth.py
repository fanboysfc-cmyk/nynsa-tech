import asyncio

import httpx
import pytest

from backend.auth import AuthenticationError, SupabaseAuthAdapter


class FakeResponse:
    def __init__(self, status_code, body=None, headers=None):
        self.status_code = status_code
        self.body = body or {}
        self.headers = headers or {}

    def json(self):
        return self.body


def test_totp_enrollment_replaces_unverified_factors_and_returns_setup_material(monkeypatch):
    deleted = []
    created = []

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, *, headers):
            assert url == "https://database.example/auth/v1/user"
            assert headers["Authorization"] == "Bearer setup-token"
            return FakeResponse(200, {
                "id": "user-id",
                "factors": [
                    {
                        "id": "unverified-factor",
                        "factor_type": "totp",
                        "status": "unverified",
                    },
                    {
                        "id": "unverified-webauthn-factor",
                        "factor_type": "webauthn",
                        "status": "unverified",
                    },
                ],
            })

        async def delete(self, url, *, headers):
            deleted.append(url)
            return FakeResponse(204)

        async def post(self, url, *, headers, json):
            created.append((url, json))
            return FakeResponse(200, {
                "id": "new-factor",
                "totp": {
                    "qr_code": "data:image/svg+xml;utf-8,<svg/>",
                    "secret": "manual-secret",
                },
            })

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter(
        "https://database.example",
        anon_key="publishable-key",
        secret_key="server-secret",
    )

    result = asyncio.run(auth.enroll_totp("setup-token", "198.51.100.5"))

    assert deleted == ["https://database.example/auth/v1/factors/unverified-factor"]
    assert created == [(
        "https://database.example/auth/v1/factors",
        {"factor_type": "totp", "friendly_name": "NYNSA TECH Authenticator"},
    )]
    assert result == {
        "factor_id": "new-factor",
        "qr_code": "data:image/svg+xml;utf-8,<svg/>",
        "secret": "manual-secret",
    }


def test_totp_enrollment_refuses_to_replace_a_verified_factor(monkeypatch):
    calls = []

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, *, headers):
            return FakeResponse(200, {
                "id": "user-id",
                "factors": [{
                    "id": "verified-factor",
                    "factor_type": "totp",
                    "status": "verified",
                }],
            })

        async def delete(self, url, *, headers):
            calls.append("delete")
            return FakeResponse(204)

        async def post(self, url, *, headers, json):
            calls.append("post")
            return FakeResponse(200)

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter("https://database.example", secret_key="server-secret")

    with pytest.raises(AuthenticationError):
        asyncio.run(auth.enroll_totp("setup-token", "198.51.100.5"))

    assert calls == []


def test_totp_factor_listing_rejects_an_unexpected_auth_response(monkeypatch):
    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, *, headers):
            return FakeResponse(200, {"factors": "invalid"})

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter("https://database.example", secret_key="server-secret")

    with pytest.raises(AuthenticationError, match="response is invalid"):
        asyncio.run(auth.list_mfa_factor_records("setup-token", "198.51.100.5"))


def test_totp_factor_listing_accepts_user_without_factor_field(monkeypatch):
    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, *, headers):
            assert url == "https://database.example/auth/v1/user"
            return FakeResponse(200, {"id": "user-id"})

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter("https://database.example", secret_key="server-secret")

    assert asyncio.run(auth.list_mfa_factors("setup-token", "198.51.100.5")) == []


def test_totp_verification_requires_a_complete_auth_session(monkeypatch):
    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, headers, json):
            return FakeResponse(200, {"access_token": "access-only"})

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter("https://database.example", secret_key="server-secret")

    with pytest.raises(AuthenticationError):
        asyncio.run(
            auth.verify_mfa(
                "factor-id",
                "challenge-id",
                "123456",
                "setup-token",
                "198.51.100.5",
            )
        )


@pytest.mark.parametrize("status_code", [400, 429, 500])
def test_password_recovery_rejects_auth_provider_errors(monkeypatch, status_code, caplog):
    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, headers, params, json):
            assert url == "https://database.example/auth/v1/recover"
            assert params == {"redirect_to": "https://nynsa-tech.example/"}
            assert json == {"email": "admin@example.com"}
            return FakeResponse(status_code, headers={"x-request-id": "safe-request-id"})

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter("https://database.example", secret_key="server-secret")

    with pytest.raises(AuthenticationError, match="Password recovery is unavailable"):
        asyncio.run(
            auth.recover_password(
                "admin@example.com",
                "198.51.100.5",
                "https://nynsa-tech.example/",
            )
        )
    assert f"status={status_code}" in caplog.text
    assert "request_id=safe-request-id" in caplog.text
    assert "admin@example.com" not in caplog.text


def test_password_recovery_reports_network_failure_without_logging_request_data(monkeypatch, caplog):
    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, headers, params, json):
            raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter("https://database.example", secret_key="server-secret")

    with pytest.raises(AuthenticationError, match="Password recovery is unavailable"):
        asyncio.run(
            auth.recover_password(
                "admin@example.com",
                "198.51.100.5",
                "https://nynsa-tech.example/",
            )
        )
    assert "ConnectError" in caplog.text
    assert "admin@example.com" not in caplog.text
    assert "198.51.100.5" not in caplog.text


def test_password_recovery_accepts_auth_provider_success(monkeypatch):
    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, headers, params, json):
            assert url == "https://database.example/auth/v1/recover"
            assert params == {"redirect_to": "https://nynsa-tech.example/"}
            assert json == {"email": "admin@example.com"}
            return FakeResponse(200)

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter("https://database.example", secret_key="server-secret")

    assert asyncio.run(
        auth.recover_password(
            "admin@example.com",
            "198.51.100.5",
            "https://nynsa-tech.example/",
        )
    ) is None


def test_username_recovery_uses_existing_email_account_without_creating_users(monkeypatch):
    requests = []

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, headers, params, json):
            requests.append((url, headers, params, json))
            return FakeResponse(200)

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter(
        "https://database.example",
        anon_key="publishable-key",
        secret_key="server-secret",
    )

    assert asyncio.run(
        auth.send_email_otp(
            "person@example.com",
            "198.51.100.5",
            "https://nynsa-tech.example/",
        )
    ) is True

    assert requests[0][0] == "https://database.example/auth/v1/otp"
    assert requests[0][1]["Sb-Forwarded-For"] == "198.51.100.5"
    assert requests[0][2] == {"redirect_to": "https://nynsa-tech.example/"}
    assert requests[0][3] == {
        "email": "person@example.com",
        "create_user": False,
    }


def test_username_recovery_verifies_otp_and_returns_only_the_auth_session_for_server_use(monkeypatch):
    requests = []

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, headers, json):
            requests.append((url, json))
            return FakeResponse(200, {"access_token": "temporary-token"})

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter(
        "https://database.example",
        anon_key="publishable-key",
        secret_key="server-secret",
    )

    result = asyncio.run(
        auth.verify_email_otp("person@example.com", "123456", "198.51.100.5")
    )

    assert requests == [(
        "https://database.example/auth/v1/verify",
        {"email": "person@example.com", "token": "123456", "type": "email"},
    )]
    assert result == {"access_token": "temporary-token"}


def test_admin_user_creation_uses_server_auth_api_and_supports_rollback(monkeypatch):
    calls = []
    user_id = "20000000-0000-0000-0000-000000000009"

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, headers, json):
            calls.append(("post", url, headers, json))
            return FakeResponse(201, {
                "id": user_id,
                "email": "cto@example.com",
            })

        async def delete(self, url, *, headers):
            calls.append(("delete", url, headers))
            return FakeResponse(204)

    monkeypatch.setattr("backend.auth.httpx.AsyncClient", lambda **kwargs: FakeClient())
    auth = SupabaseAuthAdapter(
        "https://database.example",
        anon_key="publishable-key",
        secret_key="server-secret",
    )

    created = asyncio.run(
        auth.create_user(
            "cto@example.com",
            "TemporaryPassword1!",
            "CTO Example",
        )
    )
    asyncio.run(auth.delete_user(created))

    assert created == user_id
    assert calls[0][0:2] == (
        "post",
        "https://database.example/auth/v1/admin/users",
    )
    assert calls[0][2]["apikey"] == "server-secret"
    assert calls[0][2]["Authorization"] == "Bearer server-secret"
    assert calls[0][3] == {
        "email": "cto@example.com",
        "password": "TemporaryPassword1!",
        "email_confirm": True,
        "user_metadata": {"display_name": "CTO Example"},
    }
    assert calls[1][0:2] == (
        "delete",
        f"https://database.example/auth/v1/admin/users/{user_id}",
    )
