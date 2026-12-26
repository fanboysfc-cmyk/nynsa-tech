from abc import ABC, abstractmethod
from typing import Any
import httpx


class RepositoryError(RuntimeError):
    pass


class RecordNotFound(RepositoryError):
    pass


class SupabaseRepository(ABC):
    def __init__(self, supabase_url: str, publishable_key: str, access_token: str) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.publishable_key = publishable_key
        self.access_token = access_token

    def headers(self) -> dict[str, str]:
        return {
            "apikey": self.publishable_key,
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    def handle(self, response: httpx.Response) -> Any:
        if response.status_code in (401, 403):
            raise RepositoryError("Access denied")
        if response.status_code == 404:
            raise RecordNotFound("Record not found")
        if response.status_code >= 400:
            raise RepositoryError("Persistent database request failed")
        if response.status_code == 204:
            return None
        return response.json()


class SupabasePlatformRepository(SupabaseRepository):
    async def get_profile(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/nynsa.profiles",
                headers=self.headers(),
                params={"select":"*","limit":"1"},
            )
        records = self.handle(response)
        if not records:
            raise RecordNotFound("Profile not found")
        return records[0]

    async def list_memberships(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/nynsa.memberships",
                headers=self.headers(),
                params={"select":"*,business:nynsa.businesses(*)","status":"eq.ACTIVE","order":"created_at.desc"},
            )
        return self.handle(response)

    async def list_products(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/nynsa.products",
                headers=self.headers(),
                params={"select": "*", "order": "name.asc"},
            )
        return self.handle(response)

    async def list_businesses(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/nynsa.businesses",
                headers=self.headers(),
                params={"select": "*", "order": "created_at.desc"},
            )
        return self.handle(response)

    async def create_application(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/nynsa.business_applications",
                headers={**self.headers(), "Prefer": "return=representation"},
                json=payload,
            )
        records = self.handle(response)
        return records[0] if isinstance(records, list) and records else records

    async def list_applications(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/nynsa.business_applications",
                headers=self.headers(),
                params={"select": "*", "order": "submitted_at.desc"},
            )
        return self.handle(response)

    async def approve_application(self, application_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/nynsa.approve_application",
                headers={**self.headers(),"Prefer":"return=representation"},
                json={"p_application_id": application_id},
            )
        return self.handle(response)

    async def list_entitlements(self, business_id: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/nynsa.business_entitlements",
                headers=self.headers(),
                params={"business_id":"eq."+business_id,"select":"*,product:nynsa.products(*)"},
            )
        return self.handle(response)

    async def grant_entitlement(self, business_id: str, product_key: str) -> dict[str, Any]:
        product_response = await self._get_product(product_key)
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/nynsa.business_entitlements",
                headers={**self.headers(),"Prefer":"resolution=merge-duplicates,return=representation"},
                json={
                    "business_id": business_id,
                    "product_id": product_response["id"],
                    "status": "ACTIVE",
                },
            )
        return self.handle(response)

    async def _get_product(self, product_key: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/nynsa.products",
                headers=self.headers(),
                params={"key":"eq."+product_key,"select":"id,key","limit":"1"},
            )
        records = self.handle(response)
        if not records:
            raise RecordNotFound("Product not found")
        return records[0]

    async def create_invitation(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/nynsa.create_business_invitation",
                headers={**self.headers(),"Prefer":"return=representation"},
                json={
                    "p_business_id": payload["business_id"],
                    "p_employee_name": payload["employee_name"],
                    "p_email": payload["email"],
                    "p_username": payload["username"],
                    "p_role_key": payload["role_key"],
                },
            )
        return self.handle(response)

    async def accept_invitation(self, invitation_token: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/nynsa.accept_business_invitation",
                headers={**self.headers(),"Prefer":"return=representation"},
                json={"p_invitation_token": invitation_token},
            )
        return self.handle(response)

    async def list_invitations(self, business_id: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/nynsa.business_invitations",
                headers=self.headers(),
                params={"business_id":"eq."+business_id,"select":"*","order":"created_at.desc"},
            )
        return self.handle(response)

    async def revoke_invitation(self, invitation_id: str) -> Any:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/nynsa.revoke_business_invitation",
                headers={**self.headers(),"Prefer":"return=representation"},
                json={"p_invitation_id": invitation_id},
            )
        return self.handle(response)


class SupabaseRetailOSRepository(SupabaseRepository):
    async def list_products(self, business_id: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/products",
                headers=self.headers(),
                params={"business_id":"eq."+business_id,"select":"*","order":"name.asc"},
            )
        return self.handle(response)

    async def list_inventory_balances(self, business_id: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/inventory_balances",
                headers=self.headers(),
                params={"business_id":"eq."+business_id,"select":"*"},
            )
        return self.handle(response)

    async def list_sales(self, business_id: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/sales",
                headers=self.headers(),
                params={"business_id":"eq."+business_id,"select":"*","order":"created_at.desc"},
            )
        return self.handle(response)
