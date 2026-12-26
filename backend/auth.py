from abc import ABC, abstractmethod
import httpx


class AuthenticationError(RuntimeError):
    pass


class AuthProvider(ABC):
    @abstractmethod
    async def verify_bearer_token(self, token: str) -> str:
        raise NotImplementedError


class InMemoryDevelopmentAuth(AuthProvider):
    def __init__(self, subject_by_token: dict[str, str]) -> None:
        self.subject_by_token = subject_by_token

    async def verify_bearer_token(self, token: str) -> str:
        subject = self.subject_by_token.get(token)
        if not subject:
            raise AuthenticationError("invalid development token")
        return subject


class SupabaseAuthAdapter(AuthProvider):
    def __init__(self, supabase_url: str = "", anon_key: str = "") -> None:
        self.supabase_url = supabase_url
        self.anon_key = anon_key

    async def verify_bearer_token(self, token: str) -> str:
        if not self.supabase_url or not self.anon_key:
            raise AuthenticationError("Supabase authentication is not configured")
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.supabase_url.rstrip('/')}/auth/v1/user",
                headers={
                    "apikey": self.anon_key,
                    "Authorization": f"Bearer {token}",
                },
            )
        if response.status_code != 200:
            raise AuthenticationError("Invalid or expired session")
        payload = response.json()
        subject = payload.get("id")
        if not subject:
            raise AuthenticationError("Authenticated subject is missing")
        return str(subject)
