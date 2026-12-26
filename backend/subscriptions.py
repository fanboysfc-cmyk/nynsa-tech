from enum import Enum


class SubscriptionState(str, Enum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    RENEWAL_DUE = "RENEWAL_DUE"
    GRACE_PERIOD = "GRACE_PERIOD"
    SUSPENDED = "SUSPENDED"
    CANCELLED = "CANCELLED"


ALLOWED_TRANSITIONS: dict[SubscriptionState, set[SubscriptionState]] = {
    SubscriptionState.PENDING: {SubscriptionState.ACTIVE, SubscriptionState.CANCELLED},
    SubscriptionState.ACTIVE: {
        SubscriptionState.RENEWAL_DUE,
        SubscriptionState.CANCELLED,
    },
    SubscriptionState.RENEWAL_DUE: {
        SubscriptionState.ACTIVE,
        SubscriptionState.GRACE_PERIOD,
        SubscriptionState.CANCELLED,
    },
    SubscriptionState.GRACE_PERIOD: {
        SubscriptionState.ACTIVE,
        SubscriptionState.SUSPENDED,
        SubscriptionState.CANCELLED,
    },
    SubscriptionState.SUSPENDED: {
        SubscriptionState.ACTIVE,
        SubscriptionState.CANCELLED,
    },
    SubscriptionState.CANCELLED: set(),
}


def transition_subscription(
    current: SubscriptionState,
    target: SubscriptionState,
) -> SubscriptionState:
    if target not in ALLOWED_TRANSITIONS[current]:
        raise ValueError(
            f"invalid subscription transition: {current.value} -> {target.value}"
        )
    return target
