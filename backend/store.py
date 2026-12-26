from copy import deepcopy
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import uuid4


class InMemoryStore:
    def __init__(self) -> None:
        self._lock = RLock()
        self.users: dict[str, dict] = {}
        self.memberships: dict[str, dict] = {}
        self.businesses: dict[str, dict] = {}
        self.applications: dict[str, dict] = {}
        self.audit: list[dict] = []
        self.subscriptions: dict[str, dict] = {}
        self.notifications: list[dict] = []
        self.support_requests: dict[str, dict] = {}
        self.payment_events: dict[str, dict] = {}
        self.entitlements: dict[str, set[str]] = {}
        self.development_tokens: dict[str, str] = {}
        self.platform_admins: dict[str, dict] = {}
        self.invitations: dict[str, dict] = {}

    def _next_public_id(self) -> str:
        return f"{len(self.businesses) + 1:06d}"

    def create_user(self, email: str, display_name: str) -> dict:
        with self._lock:
            for user in self.users.values():
                if user["email"].lower() == email.lower():
                    raise ValueError("email already registered")
            user = {
                "id": str(uuid4()),
                "email": email.lower(),
                "display_name": display_name,
                "email_verified": False,
            }
            self.users[user["id"]] = user
            token = f"dev-{user['id']}"
            self.development_tokens[token] = user["id"]
            return deepcopy(user)

    def create_application(self, owner_id: str, payload: dict) -> dict:
        with self._lock:
            for application in self.applications.values():
                if application["owner_id"] == owner_id and application["status"] in (
                    "PENDING_REVIEW",
                    "INFORMATION_REQUESTED",
                    "APPROVED",
                ):
                    raise ValueError("an application already exists")
            application = {
                "id": str(uuid4()),
                "owner_id": owner_id,
                "status": "PENDING_REVIEW",
                "business_name": payload["business_name"],
                "legal_name": payload.get("legal_name"),
                "tax_identifier": payload.get("tax_identifier"),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            self.applications[application["id"]] = application
            self.audit_event(owner_id, "business_application.submitted", application["id"])
            return deepcopy(application)

    def approve_application(self, application_id: str, admin_id: str) -> dict:
        with self._lock:
            application = self.applications.get(application_id)
            if not application:
                raise KeyError("application not found")
            if application["status"] == "APPROVED":
                return deepcopy(application)
            if application["status"] not in ("PENDING_REVIEW", "INFORMATION_REQUESTED"):
                raise ValueError("application cannot be approved")
            business_id = str(uuid4())
            business = {
                "id": business_id,
                "public_id": f"NYN-BIZ-{self._next_public_id()}",
                "name": application["business_name"],
                "legal_name": application.get("legal_name"),
                "tax_identifier": application.get("tax_identifier"),
                "status": "ACTIVE",
            }
            membership_id = str(uuid4())
            membership = {
                "id": membership_id,
                "business_id": business_id,
                "user_id": application["owner_id"],
                "role": "owner",
                "username": "owner",
                "is_active": True,
            }
            self.businesses[business_id] = business
            self.memberships[membership_id] = membership
            application["status"] = "APPROVED"
            self.audit_event(admin_id, "business_application.approved", application_id)
            return deepcopy(application)

    def audit_event(self, actor_id: str, action: str, entity_id: str) -> None:
        self.audit.append({
            "id": str(uuid4()),
            "actor_id": actor_id,
            "action": action,
            "entity_id": entity_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

    def memberships_for(self, user_id: str) -> list[dict]:
        with self._lock:
            return deepcopy([
                membership for membership in self.memberships.values()
                if membership["user_id"] == user_id and membership["is_active"]
            ])

    def set_platform_admin(self, user_id: str, position: str) -> None:
        destinations = {
            "CEO": "/admin/executive",
            "COO": "/admin/operations",
            "CTO": "/admin/technology",
            "CFO": "/admin/finance",
            "Head of Marketing & Communications": "/admin/marketing",
        }
        self.platform_admins[user_id] = {
            "user_id": user_id,
            "position": position,
            "destination": destinations.get(position),
            "is_active": bool(destinations.get(position)),
        }

    def create_invitation(
        self,
        business_id: str,
        owner_id: str,
        employee_name: str,
        email: str,
        username: str,
        role_key: str,
    ) -> dict:
        import hashlib
        from secrets import token_urlsafe
        if role_key not in ("manager", "receptionist", "accountant"):
            raise ValueError("Only delegated employee roles may be invited")
        raw_token = token_urlsafe(32)
        invitation = {
            "id": str(uuid4()),
            "business_id": business_id,
            "created_by": owner_id,
            "employee_name": employee_name,
            "email": email.lower(),
            "username": username.lower(),
            "role_key": role_key,
            "token_hash": hashlib.sha256(raw_token.encode()).hexdigest(),
            "expires_at": (
                datetime.now(timezone.utc) + timedelta(days=7)
            ).isoformat(),
            "status": "PENDING",
        }
        self.invitations[invitation["id"]] = invitation
        response = deepcopy(invitation)
        response["invitation_token"] = raw_token
        return response
