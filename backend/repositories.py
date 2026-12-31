from abc import ABC, abstractmethod
from typing import Any
import httpx


class RepositoryError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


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
            raise RepositoryError("Access denied", response.status_code)
        if response.status_code == 404:
            raise RecordNotFound("Record not found", response.status_code)
        if response.status_code >= 400:
            raise RepositoryError(
                "Persistent database request failed",
                response.status_code,
            )
        if response.status_code == 204:
            return None
        return response.json()


class SupabasePlatformRepository(SupabaseRepository):
    def __init__(
        self,
        supabase_url: str,
        publishable_key: str,
        access_token: str,
        secret_key: str = "",
    ) -> None:
        super().__init__(supabase_url, publishable_key, access_token)
        self.secret_key = secret_key

    def headers(self) -> dict[str, str]:
        return {
            **super().headers(),
            "Accept-Profile": "nynsa",
            "Content-Profile": "nynsa",
        }

    def privileged_headers(self) -> dict[str, str]:
        if not self.secret_key:
            raise RepositoryError("Server-side Supabase access is not configured")
        return {
            "apikey": self.secret_key,
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
            "Accept-Profile": "nynsa",
            "Content-Profile": "nynsa",
        }

    async def get_profile(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/profiles",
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
                f"{self.base_url}/rest/v1/memberships",
                headers=self.headers(),
                params={
                    "select": "*,business:businesses(*,subscription:subscriptions(state),branches(*)),"
                    "branch_assignments:branch_assignments(*,branch:branches(*))",
                    "status": "eq.ACTIVE",
                    "order": "created_at.desc",
                },
            )
        return self.handle(response)

    async def get_business_subscription(self, business_id: str) -> dict[str, Any] | None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/subscriptions",
                headers=self.headers(),
                params={
                    "business_id": f"eq.{business_id}",
                    "select": "*,plan:plans(name,price,currency,interval)",
                    "limit": "1",
                },
            )
        records = self.handle(response)
        return records[0] if records else None

    async def list_invoices(self, business_id: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/invoices",
                headers=self.headers(),
                params={
                    "business_id": f"eq.{business_id}",
                    "select": "invoice_number,amount,currency,due_at,status,created_at",
                    "order": "created_at.desc",
                },
            )
        return self.handle(response)

    async def get_platform_admin(self, user_id: str) -> dict[str, Any] | None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/platform_admins",
                headers=self.headers(),
                params={"user_id": f"eq.{user_id}", "select": "*", "limit": "1"},
            )
        records = self.handle(response)
        return records[0] if records else None

    async def get_platform_admin_bootstrap_status(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/platform_admin_bootstrap_status",
                headers=self.privileged_headers(),
                json={},
            )
        result = self.handle(response)
        if not isinstance(result, dict):
            raise RepositoryError("Administrator bootstrap status response is invalid")
        return result

    async def register_platform_admin(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/register_platform_admin_with_username",
                headers=self.privileged_headers(),
                json=payload,
            )
        result = self.handle(response)
        if not isinstance(result, dict):
            raise RepositoryError("Administrator registration response is invalid")
        return result

    async def resolve_username_email(self, username: str) -> str | None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/resolve_username_email",
                headers=self.privileged_headers(),
                json={"p_username": username},
            )
        result = self.handle(response)
        return result if isinstance(result, str) and result else None

    async def get_username_for_user(self, user_id: str) -> str | None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/username_for_user",
                headers=self.privileged_headers(),
                json={"p_user_id": user_id},
            )
        result = self.handle(response)
        return result if isinstance(result, str) and result else None

    async def resolve_platform_admin_email(self, nynsa_id: str) -> str | None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/resolve_platform_admin_email",
                headers=self.privileged_headers(),
                json={"p_nynsa_id": nynsa_id},
            )
        result = self.handle(response)
        return result if isinstance(result, str) and result else None

    async def get_platform_admin_nynsa_id_for_user(self, user_id: str) -> str | None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/platform_admin_nynsa_id_for_user",
                headers=self.privileged_headers(),
                json={"p_user_id": user_id},
            )
        result = self.handle(response)
        return result if isinstance(result, str) and result else None

    async def get_platform_admin_dashboard(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/platform_admin_dashboard_summary",
                headers=self.headers(),
                json={},
            )
        result = self.handle(response)
        if not isinstance(result, dict):
            raise RepositoryError("Administrator dashboard response is invalid")
        return result

    async def update_platform_admin_profile(
        self,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/update_platform_admin_profile",
                headers=self.headers(),
                json={
                    "p_display_name": payload["display_name"],
                    "p_username": payload["username"],
                },
            )
        result = self.handle(response)
        if not isinstance(result, dict):
            raise RepositoryError("Administrator profile response is invalid")
        return result

    async def is_platform_position(self, position: str) -> bool:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/has_platform_position",
                headers=self.headers(),
                json={"p_position": position},
            )
        return bool(self.handle(response))

    async def list_platform_announcements(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/platform_announcements",
                headers=self.headers(),
                params={
                    "select": "id,title,body,created_at",
                    "order": "created_at.desc",
                    "limit": "100",
                },
            )
        records = self.handle(response)
        if not isinstance(records, list):
            raise RepositoryError("Administrator announcements response is invalid")
        return records

    async def create_platform_announcement(
        self,
        user_id: str,
        title: str,
        body: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/platform_announcements",
                headers={**self.headers(), "Prefer": "return=representation"},
                json={"created_by": user_id, "title": title, "body": body},
            )
        records = self.handle(response)
        if not isinstance(records, list) or not records or not isinstance(records[0], dict):
            raise RepositoryError("Administrator announcement response is invalid")
        return records[0]

    async def _list_platform_admin_records(
        self,
        table: str,
        select: str,
        params: dict[str, str],
    ) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/{table}",
                headers=self.headers(),
                params={"select": select, **params},
            )
        records = self.handle(response)
        if not isinstance(records, list):
            raise RepositoryError("Administrator records response is invalid")
        return records

    async def _create_platform_admin_record(
        self,
        table: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/{table}",
                headers={**self.headers(), "Prefer": "return=representation"},
                json=payload,
            )
        records = self.handle(response)
        if not isinstance(records, list) or not records or not isinstance(records[0], dict):
            raise RepositoryError("Administrator record response is invalid")
        return records[0]

    async def _update_platform_admin_record(
        self,
        table: str,
        record_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.patch(
                f"{self.base_url}/rest/v1/{table}",
                headers={**self.headers(), "Prefer": "return=representation"},
                params={"id": f"eq.{record_id}", "select": "*"},
                json=payload,
            )
        records = self.handle(response)
        if not isinstance(records, list):
            raise RepositoryError("Administrator record response is invalid")
        if not records:
            raise RecordNotFound("Administrator record not found")
        return records[0]

    async def list_platform_admin_work_items(
        self,
        department: str | None = None,
    ) -> list[dict[str, Any]]:
        params = {
            "order": "due_at.asc.nullslast,updated_at.desc",
            "limit": "500",
        }
        if department:
            params["department"] = f"eq.{department}"
        return await self._list_platform_admin_records(
            "platform_admin_work_items",
            "id,department,item_type,title,description,parent_id,status,priority,assignee,"
            "starts_at,due_at,created_at,updated_at",
            params,
        )

    async def create_platform_admin_work_item(
        self,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return await self._create_platform_admin_record(
            "platform_admin_work_items",
            payload,
        )

    async def update_platform_admin_work_item(
        self,
        item_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return await self._update_platform_admin_record(
            "platform_admin_work_items",
            item_id,
            payload,
        )

    async def list_platform_admin_campaign_metrics(self) -> list[dict[str, Any]]:
        return await self._list_platform_admin_records(
            "platform_admin_campaign_metrics",
            "id,campaign_id,metric_name,metric_value,unit,measured_at,source,created_at,updated_at",
            {"order": "measured_at.desc,updated_at.desc", "limit": "500"},
        )

    async def create_platform_admin_campaign_metric(
        self,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return await self._create_platform_admin_record(
            "platform_admin_campaign_metrics",
            payload,
        )

    async def update_platform_admin_campaign_metric(
        self,
        metric_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return await self._update_platform_admin_record(
            "platform_admin_campaign_metrics",
            metric_id,
            payload,
        )

    async def list_platform_admin_financial_records(self) -> list[dict[str, Any]]:
        return await self._list_platform_admin_records(
            "platform_admin_financial_records",
            "id,record_type,title,description,amount,currency,record_date,period_start,"
            "period_end,reference,status,created_at,updated_at",
            {"order": "record_date.desc,updated_at.desc", "limit": "500"},
        )

    async def create_platform_admin_financial_record(
        self,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return await self._create_platform_admin_record(
            "platform_admin_financial_records",
            payload,
        )

    async def update_platform_admin_financial_record(
        self,
        record_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return await self._update_platform_admin_record(
            "platform_admin_financial_records",
            record_id,
            payload,
        )

    async def list_platform_admin_notifications(self) -> list[dict[str, Any]]:
        return await self._list_platform_admin_records(
            "platform_admin_notifications",
            "id,title,body,audience_positions,status,published_at,withdrawn_at,"
            "created_at,updated_at",
            {"order": "updated_at.desc", "limit": "100"},
        )

    async def list_platform_admin_audit(self) -> list[dict[str, Any]]:
        return await self._list_platform_admin_records(
            "platform_admin_audit",
            "id,actor_id,actor_position,actor_display_name,resource_scope,"
            "resource_type,resource_id,operation,created_at",
            {"order": "created_at.desc", "limit": "100"},
        )

    async def create_platform_admin_notification(
        self,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return await self._create_platform_admin_record(
            "platform_admin_notifications",
            payload,
        )

    async def update_platform_admin_notification(
        self,
        notification_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return await self._update_platform_admin_record(
            "platform_admin_notifications",
            notification_id,
            payload,
        )

    async def is_active_session(self, session_id: str, user_id: str) -> bool:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/is_active_session",
                headers=self.headers(),
                json={"p_session_id": session_id, "p_user_id": user_id},
            )
        return bool(self.handle(response))

    async def is_business_subscription_active(self, business_id: str) -> bool:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/is_business_subscription_active",
                headers=self.headers(),
                json={"p_business_id": business_id},
            )
        return bool(self.handle(response))

    async def resolve_staff_email(
        self,
        business_uid: str | None,
        staff_id: str,
    ) -> str | None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/resolve_staff_email",
                headers=self.privileged_headers(),
                json={"p_business_uid": business_uid, "p_staff_id": staff_id},
            )
        return self.handle(response)

    async def record_auth_event(self, payload: dict[str, Any]) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/record_auth_event",
                headers=self.privileged_headers(),
                json={"p_event": payload},
            )
        self.handle(response)

    async def complete_password_change(self, user_id: str) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/complete_password_change",
                headers=self.privileged_headers(),
                json={"p_user_id": user_id},
            )
        self.handle(response)

    async def is_signin_rate_limited(
        self,
        account_hash: str,
        ip_hash: str,
    ) -> bool:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/is_signin_rate_limited",
                headers=self.privileged_headers(),
                json={
                    "p_account_hash": account_hash,
                    "p_ip_hash": ip_hash,
                },
            )
        return bool(self.handle(response))

    async def list_products(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/products",
                headers=self.headers(),
                params={"select": "*", "order": "name.asc"},
            )
        return self.handle(response)

    async def list_businesses(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/businesses",
                headers=self.headers(),
                params={"select": "*", "order": "created_at.desc"},
            )
        return self.handle(response)

    async def create_application(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/business_applications",
                headers={**self.headers(), "Prefer": "return=representation"},
                json=payload,
            )
        records = self.handle(response)
        return records[0] if isinstance(records, list) and records else records

    async def list_applications(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/business_applications",
                headers=self.headers(),
                params={"select": "*", "order": "submitted_at.desc"},
            )
        return self.handle(response)

    async def approve_application(self, application_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/approve_application",
                headers={**self.headers(),"Prefer":"return=representation"},
                json={"p_application_id": application_id},
            )
        return self.handle(response)

    async def list_entitlements(self, business_id: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/business_entitlements",
                headers=self.headers(),
                params={"business_id":"eq."+business_id,"select":"*,product:nynsa.products(*)"},
            )
        return self.handle(response)

    async def grant_entitlement(self, business_id: str, product_key: str) -> dict[str, Any]:
        product_response = await self._get_product(product_key)
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/business_entitlements",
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
                f"{self.base_url}/rest/v1/products",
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
                f"{self.base_url}/rest/v1/rpc/create_business_invitation",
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
                f"{self.base_url}/rest/v1/rpc/accept_business_invitation",
                headers={**self.headers(),"Prefer":"return=representation"},
                json={"p_invitation_token": invitation_token},
            )
        return self.handle(response)

    async def list_invitations(self, business_id: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/business_invitations",
                headers=self.headers(),
                params={"business_id":"eq."+business_id,"select":"*","order":"created_at.desc"},
            )
        return self.handle(response)

    async def revoke_invitation(self, invitation_id: str) -> Any:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/rpc/revoke_business_invitation",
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
