"""Roles and permissions. The matrix lives in code so it is reviewed and tested."""

PERMISSIONS = (
    "payments:read",
    "payments:create",
    "payments:refund",
    "wallets:read",
    "wallets:manage",
    "ledger:read",
    "ledger:reverse",
    "recon:run",
    "fraud:read",
    "fraud:decide",
    "compliance:read",
    "compliance:manage",
    "workflows:read",
    "workflows:manage",
    "workflows:run",
    "developers:manage",
    "org:manage",
    "audit:read",
)

_READ = {p for p in PERMISSIONS if p.endswith(":read")}

ROLES = {
    "owner": set(PERMISSIONS),
    "admin": set(PERMISSIONS),
    "finance": _READ
    | {
        "payments:create",
        "payments:refund",
        "wallets:manage",
        "ledger:reverse",
        "recon:run",
        "workflows:run",
    },
    "risk_analyst": _READ | {"fraud:decide", "compliance:manage"},
    "developer": _READ
    | {"developers:manage", "workflows:manage", "workflows:run", "payments:create"},
    "viewer": set(_READ) - {"audit:read"},
}


def role_has(role: str, permission: str) -> bool:
    if permission not in PERMISSIONS:
        raise ValueError(f"Unknown permission '{permission}'")
    return permission in ROLES.get(role, set())


def permissions_for(role: str) -> list:
    return sorted(ROLES.get(role, set()))
