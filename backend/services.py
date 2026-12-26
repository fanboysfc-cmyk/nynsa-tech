from backend.domain import Permission, ROLE_PERMISSIONS, Role
from backend.errors import PlatformError
from backend.store import InMemoryStore


class AuthorisationService:
    def __init__(self, store: InMemoryStore) -> None:
        self.store = store

    def membership(self, user_id: str, business_id: str) -> dict:
        for membership in self.store.memberships_for(user_id):
            if membership["business_id"] == business_id:
                return membership
        raise PlatformError(403, "TENANT_ACCESS_DENIED", "No authorised membership for this business")

    def require_permission(self, user_id: str, business_id: str, permission: Permission) -> dict:
        membership = self.membership(user_id, business_id)
        role = Role(membership["role"])
        if permission not in ROLE_PERMISSIONS[role]:
            raise PlatformError(403, "PERMISSION_DENIED", "The authenticated user lacks this permission")
        return membership
