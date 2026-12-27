import asyncio
import time
from ipaddress import ip_address
from typing import Any

import httpx
import jwt
from jwt.exceptions import PyJWTError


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

    async def recover_password(self, email: str, client_ip: str) -> None:
        if not self.supabase_url or not self.secret_key:
            raise AuthenticationError("Authentication is not configured.")
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.issuer}/recover",
                headers=self._headers(client_ip=client_ip),
                json={"email": email},
            )
        if response.status_code >= 500:
            raise AuthenticationError("Password recovery is unavailable.")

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

    async def list_mfa_factors(
        self,
        access_token: str,
        client_ip: str,
    ) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.issuer}/factors",
                headers=self._headers(access_token, client_ip),
            )
        if response.status_code != 200:
            raise AuthenticationError("Those details don’t match.")
        payload = response.json()
        return [
            factor
            for factor in payload.get("totp", [])
            if factor.get("status") == "verified"
        ]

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
        challenge_id = response.json().get("id")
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
        return response.json()

    async def sign_out_locally(self, access_token: str, client_ip: str) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.issuer}/logout?scope=local",
                headers=self._headers(access_token, client_ip),
            )
        if response.status_code >= 400:
            raise AuthenticationError("The session could not be ended.")
