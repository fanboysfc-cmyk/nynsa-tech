import asyncio
import logging
import re
import time
from ipaddress import ip_address
from typing import Any

import httpx
import jwt
from jwt.exceptions import PyJWTError


logger = logging.getLogger(__name__)


class AuthenticationError(RuntimeError):
    pass


class AuthProvider:
    async def verify_bearer_token(self, token: str) -> str:
        raise NotImplementedError


class InMemoryDevelopmentAuth(AuthProvider):
    def __init__(self, subject_by_token: dict[str, str]) -> None:
        self.subject_by_token = subject_by_token

    async def verify_bearer_token(self, token: str) -> str:
        subject = self.subject_by_token.get(token)
        if not subject:
            raise AuthenticationError("The session is invalid.")
        return subject


class SupabaseAuthAdapter(AuthProvider):
    def __init__(
        self,
        supabase_url: str = "",
        anon_key: str = "",
        secret_key: str = "",
        jwt_secret: str = "",
    ) -> None:
        self.supabase_url = supabase_url.rstrip("/")
        self.anon_key = anon_key
        self.secret_key = secret_key
        self.jwt_secret = jwt_secret
        self._jwks: dict[str, dict[str, Any]] = {}
        self._jwks_expires_at = 0.0
        self._jwks_lock = asyncio.Lock()

    @property
    def issuer(self) -> str:
        return f"{self.supabase_url}/auth/v1"

    def _headers(self, token: str | None = None, client_ip: str | None = None) -> dict[str, str]:
        api_key = self.secret_key or self.anon_key
        if not api_key:
            raise AuthenticationError("Authentication is not configured.")
        headers = {"apikey": api_key, "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if client_ip and self.secret_key:
            try:
                headers["Sb-Forwarded-For"] = str(ip_address(client_ip))
            except ValueError as exc:
                raise AuthenticationError("The client address is invalid.") from exc
        return headers

    def _admin_headers(self) -> dict[str, str]:
        if not self.secret_key:
            raise AuthenticationError("Administrator provisioning is not configured.")
        return {
            **self._headers(),
            "Authorization": f"Bearer {self.secret_key}",
        }

    async def _get_jwks(self) -> dict[str, dict[str, Any]]:
        if time.monotonic() < self._jwks_expires_at and self._jwks:
            return self._jwks

        async with self._jwks_lock:
            if time.monotonic() < self._jwks_expires_at and self._jwks:
                return self._jwks
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    f"{self.issuer}/.well-known/jwks.json",
                    headers=self._headers(),
                )
            if response.status_code != 200:
                raise AuthenticationError("The authentication signing keys are unavailable.")
            keys = response.json().get("keys", [])
            jwks = {
                item["kid"]: item
                for item in keys
                if isinstance(item, dict) and item.get("kid")
            }
            if not jwks:
                raise AuthenticationError("The authentication signing keys are unavailable.")
            self._jwks = jwks
            self._jwks_expires_at = time.monotonic() + 300
            return jwks

    async def verify_access_token(
        self,
        token: str,
        client_ip: str | None = None,
    ) -> dict[str, Any]:
        if not self.supabase_url or not self.anon_key:
            raise AuthenticationError("Authentication is not configured.")
        try:
            header = jwt.get_unverified_header(token)
            algorithm = header.get("alg")
            if algorithm == "HS256":
                if not self.jwt_secret:
                    raise AuthenticationError("The authentication signing key is unavailable.")
                signing_key: Any = self.jwt_secret
                allowed_algorithms = ["HS256"]
            elif algorithm in ("ES256", "RS256"):
                key_data = (await self._get_jwks()).get(header.get("kid"))
                if not key_data:
                    raise AuthenticationError("The authentication signing key is unavailable.")
                signing_key = jwt.PyJWK.from_dict(key_data).key
                allowed_algorithms = [algorithm]
            else:
                raise AuthenticationError("The session is invalid.")

            claims = jwt.decode(
                token,
                signing_key,
                algorithms=allowed_algorithms,
                audience="authenticated",
                issuer=self.issuer,
                options={"require": ["exp", "iat", "iss", "sub", "aud"]},
            )
        except PyJWTError as exc:
            raise AuthenticationError("The session is invalid.") from exc

        if not claims.get("session_id"):
            raise AuthenticationError("The session is invalid.")

        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.issuer}/user",
                headers=self._headers(token, client_ip),
            )
        if response.status_code != 200:
            raise AuthenticationError("The session is invalid or expired.")
        if str(response.json().get("id", "")) != str(claims["sub"]):
            raise AuthenticationError("The session is invalid.")
        return claims

    async def verify_bearer_token(self, token: str) -> str:
        claims = await self.verify_access_token(token)
        return str(claims["sub"])

    async def sign_in_with_password(
        self,
        email: str,
        password: str,
        client_ip: str,
    ) -> dict[str, Any]:
        if not self.supabase_url or not self.secret_key:
            raise AuthenticationError("Authentication is not configured.")
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.issuer}/token?grant_type=password",
                headers=self._headers(client_ip=client_ip),
                json={"email": email, "password": password},
            )
        if response.status_code >= 400:
            raise AuthenticationError("Those details don’t match.")
        return response.json()

    async def refresh_session(
        self,
        refresh_token: str,
        client_ip: str,
    ) -> dict[str, Any]:
        if not self.supabase_url or not self.secret_key:
            raise AuthenticationError("Authentication is not configured.")
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.issuer}/token?grant_type=refresh_token",
                headers=self._headers(client_ip=client_ip),
                json={"refresh_token": refresh_token},
            )
        if response.status_code >= 400:
            raise AuthenticationError("Please sign in again.")
        return response.json()

    async def recover_password(
        self,
        email: str,
        client_ip: str,
        redirect_to: str,
    ) -> None:
        if not self.supabase_url or not self.secret_key:
            raise AuthenticationError("Authentication is not configured.")
        async with httpx.AsyncClient(timeout=15) as client:
            try:
                response = await client.post(
                    f"{self.issuer}/recover",
                    headers=self._headers(client_ip=client_ip),
                    params={"redirect_to": redirect_to},
                    json={"email": email},
                )
            except httpx.HTTPError as exc:
                logger.warning(
                    "Supabase Auth password recovery request failed (%s)",
                    type(exc).__name__,
                )
                raise AuthenticationError(
                    "Password recovery is unavailable."
                ) from exc
        if not 200 <= response.status_code < 300:
            request_id = (
                response.headers.get("x-request-id")
                or response.headers.get("sb-request-id")
            )
            if not request_id or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", request_id):
                request_id = "unavailable"
            logger.warning(
                "Supabase Auth rejected password recovery (status=%s, request_id=%s)",
                response.status_code,
                request_id,
            )
            raise AuthenticationError("Password recovery is unavailable.")

    async def send_email_otp(
        self,
        email: str,
        client_ip: str,
        redirect_to: str,
    ) -> bool:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.issuer}/otp",
                headers=self._headers(client_ip=client_ip),
                params={"redirect_to": redirect_to},
                json={"email": email, "create_user": False},
            )
        if response.status_code < 400:
            return True
        if response.status_code in (400, 404, 422, 429):
            return False
        logger.warning(
            "Supabase Auth rejected username recovery (status=%s)",
            response.status_code,
        )
        raise AuthenticationError("Username recovery is unavailable.")

    async def verify_email_otp(
        self,
        email: str,
        code: str,
        client_ip: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.issuer}/verify",
                headers=self._headers(client_ip=client_ip),
                json={"email": email, "token": code, "type": "email"},
            )
        if response.status_code >= 400:
            raise AuthenticationError("The verification code is invalid or expired.")
        try:
            session = response.json()
        except ValueError as exc:
            raise AuthenticationError("The verification response is invalid.") from exc
        if not isinstance(session, dict) or not session.get("access_token"):
            raise AuthenticationError("The verification response is invalid.")
        return session

    async def update_password(
        self,
        access_token: str,
        password: str,
        client_ip: str,
    ) -> None:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.put(
                f"{self.issuer}/user",
                headers=self._headers(access_token, client_ip),
                json={"password": password},
            )
        if response.status_code >= 400:
            raise AuthenticationError("The password could not be updated.")

    async def update_email(
        self,
        access_token: str,
        email: str,
        client_ip: str,
    ) -> None:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.put(
                f"{self.issuer}/user",
                headers=self._headers(access_token, client_ip),
                json={"email": email},
            )
        if response.status_code >= 400:
            raise AuthenticationError("The recovery email could not be updated.")

    async def create_user(
        self,
        email: str,
        password: str,
        display_name: str,
    ) -> str:
        if not self.secret_key:
            raise AuthenticationError("Administrator provisioning is not configured.")
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.issuer}/admin/users",
                headers=self._admin_headers(),
                json={
                    "email": email,
                    "password": password,
                    "email_confirm": True,
                    "user_metadata": {"display_name": display_name},
                },
            )
        if response.status_code >= 400:
            raise AuthenticationError("The administrator account could not be created.")
        try:
            user = response.json()
        except ValueError as exc:
            raise AuthenticationError("The administrator account response is invalid.") from exc
        user_id = user.get("id") if isinstance(user, dict) else None
        returned_email = user.get("email") if isinstance(user, dict) else None
        if not user_id or str(returned_email or "").strip().lower() != email:
            raise AuthenticationError("The administrator account response is invalid.")
        return str(user_id)

    async def delete_user(self, user_id: str) -> None:
        if not self.secret_key:
            raise AuthenticationError("Administrator provisioning is not configured.")
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.delete(
                f"{self.issuer}/admin/users/{user_id}",
                headers=self._admin_headers(),
            )
        if response.status_code >= 400:
            raise AuthenticationError("The unassigned administrator account could not be removed.")

    async def list_mfa_factor_records(
        self,
        access_token: str,
        client_ip: str,
    ) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.issuer}/user",
                headers=self._headers(access_token, client_ip),
            )
        if response.status_code != 200:
            logger.warning(
                "Supabase Auth rejected MFA user lookup (status=%s)",
                response.status_code,
            )
            raise AuthenticationError("Authenticator verification is unavailable.")
        try:
            payload = response.json()
        except ValueError as exc:
            logger.warning("Supabase Auth returned invalid MFA user JSON")
            raise AuthenticationError("Authenticator verification response is invalid.") from exc
        factors = payload.get("factors", []) if isinstance(payload, dict) else None
        if not isinstance(factors, list) or any(
            not isinstance(factor, dict)
            or not factor.get("id")
            or not factor.get("status")
            or not factor.get("factor_type")
            for factor in factors
        ):
            logger.warning("Supabase Auth returned invalid MFA user data")
            raise AuthenticationError("Authenticator verification response is invalid.")
        return [factor for factor in factors if factor.get("factor_type") == "totp"]

    async def list_mfa_factors(
        self,
        access_token: str,
        client_ip: str,
    ) -> list[dict[str, Any]]:
        factors = await self.list_mfa_factor_records(access_token, client_ip)
        return [factor for factor in factors if factor.get("status") == "verified"]

    async def enroll_totp(
        self,
        access_token: str,
        client_ip: str,
    ) -> dict[str, Any]:
        factors = await self.list_mfa_factor_records(access_token, client_ip)
        if any(factor.get("status") == "verified" for factor in factors):
            raise AuthenticationError("An authenticator is already enrolled.")

        async with httpx.AsyncClient(timeout=10) as client:
            for factor in factors:
                response = await client.delete(
                    f"{self.issuer}/factors/{factor['id']}",
                    headers=self._headers(access_token, client_ip),
                )
                if response.status_code >= 400:
                    raise AuthenticationError("The previous authenticator setup could not be cleared.")

            response = await client.post(
                f"{self.issuer}/factors",
                headers=self._headers(access_token, client_ip),
                json={
                    "factor_type": "totp",
                    "friendly_name": "NYNSA TECH Authenticator",
                },
            )
        if response.status_code >= 400:
            raise AuthenticationError("Authenticator setup could not be started.")
        try:
            factor = response.json()
        except ValueError as exc:
            raise AuthenticationError("Authenticator setup response is incomplete.") from exc
        totp = factor.get("totp") if isinstance(factor, dict) else None
        if (
            not isinstance(factor, dict)
            or not factor.get("id")
            or not isinstance(totp, dict)
            or not isinstance(totp.get("qr_code"), str)
            or not totp.get("qr_code")
            or not isinstance(totp.get("secret"), str)
            or not totp.get("secret")
        ):
            raise AuthenticationError("Authenticator setup response is incomplete.")
        return {
            "factor_id": str(factor["id"]),
            "qr_code": str(totp["qr_code"]),
            "secret": str(totp["secret"]),
        }

    async def challenge_mfa(
        self,
        factor_id: str,
        access_token: str,
        client_ip: str,
    ) -> str:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.issuer}/factors/{factor_id}/challenge",
                headers=self._headers(access_token, client_ip),
                json={},
            )
        if response.status_code >= 400:
            raise AuthenticationError("Those details don’t match.")
        payload = response.json()
        challenge_id = payload.get("id") if isinstance(payload, dict) else None
        if not challenge_id:
            raise AuthenticationError("Those details don’t match.")
        return str(challenge_id)

    async def verify_mfa(
        self,
        factor_id: str,
        challenge_id: str,
        code: str,
        access_token: str,
        client_ip: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.issuer}/factors/{factor_id}/verify",
                headers=self._headers(access_token, client_ip),
                json={"challenge_id": challenge_id, "code": code},
            )
        if response.status_code >= 400:
            raise AuthenticationError("Those details don’t match.")
        session = response.json()
        if (
            not isinstance(session, dict)
            or not session.get("access_token")
            or not session.get("refresh_token")
        ):
            raise AuthenticationError("Those details don’t match.")
        return session

    async def sign_out_locally(self, access_token: str, client_ip: str) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.issuer}/logout?scope=local",
                headers=self._headers(access_token, client_ip),
            )
        if response.status_code >= 400:
            raise AuthenticationError("The session could not be ended.")
