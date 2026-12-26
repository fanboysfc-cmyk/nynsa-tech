from enum import Enum


class Role(str, Enum):
    NYNSA_TECH_ADMIN = "nynsa_tech_admin"
    OWNER = "owner"
    MANAGER = "manager"
    RECEPTIONIST = "receptionist"
    ACCOUNTANT = "accountant"


class ApplicationStatus(str, Enum):
    PENDING_REVIEW = "PENDING_REVIEW"
    INFORMATION_REQUESTED = "INFORMATION_REQUESTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class Permission(str, Enum):
    PLATFORM_BUSINESSES_APPROVE = "platform.businesses.approve"
    PLATFORM_PRODUCTS_MANAGE = "platform.products.manage"
    PLATFORM_SUBSCRIPTIONS_MANAGE = "platform.subscriptions.manage"
    BUSINESS_MEMBERS_MANAGE = "business.members.manage"
    BUSINESS_SETTINGS_MANAGE = "business.settings.manage"
    RETAIL_INVENTORY_ADJUST = "retail.inventory.adjust"
    RETAIL_SALES_CREATE = "retail.sales.create"
    RETAIL_SALES_REFUND = "retail.sales.refund"
    RETAIL_EXPENSES_MANAGE = "retail.expenses.manage"
    RETAIL_REPORTS_VIEW = "retail.reports.view"
    PLATFORM_SUPPORT_MANAGE = "platform.support.manage"
    BUSINESS_NOTIFICATIONS_VIEW = "business.notifications.view"
    AI_PROVIDER_TEST = "ai.provider.test"
    ACCOUNT_SETTINGS_MANAGE = "account.settings.manage"


ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.NYNSA_TECH_ADMIN: {
        Permission.PLATFORM_BUSINESSES_APPROVE,
        Permission.PLATFORM_PRODUCTS_MANAGE,
        Permission.PLATFORM_SUBSCRIPTIONS_MANAGE,
        Permission.PLATFORM_SUPPORT_MANAGE,
        Permission.BUSINESS_NOTIFICATIONS_VIEW,
        Permission.AI_PROVIDER_TEST,
        Permission.ACCOUNT_SETTINGS_MANAGE,
    },
    Role.OWNER: {
        Permission.BUSINESS_MEMBERS_MANAGE,
        Permission.BUSINESS_SETTINGS_MANAGE,
        Permission.RETAIL_INVENTORY_ADJUST,
        Permission.RETAIL_SALES_CREATE,
        Permission.RETAIL_SALES_REFUND,
        Permission.RETAIL_EXPENSES_MANAGE,
        Permission.RETAIL_REPORTS_VIEW,
    },
    Role.MANAGER: {
        Permission.BUSINESS_SETTINGS_MANAGE,
        Permission.RETAIL_INVENTORY_ADJUST,
        Permission.RETAIL_SALES_CREATE,
        Permission.RETAIL_SALES_REFUND,
        Permission.RETAIL_EXPENSES_MANAGE,
        Permission.RETAIL_REPORTS_VIEW,
    },
    Role.RECEPTIONIST: {
        Permission.RETAIL_SALES_CREATE,
    },
    Role.ACCOUNTANT: {
        Permission.RETAIL_EXPENSES_MANAGE,
        Permission.RETAIL_REPORTS_VIEW,
    },
}
