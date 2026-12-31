"""Roles and what they allow. Roles do not include each other: a user can have several."""

from collections.abc import Iterable
from enum import StrEnum


class Permission(StrEnum):
    WORKFLOW_EDIT = "workflow:edit"
    WORKFLOW_PUBLISH = "workflow:publish"
    RUN_START = "run:start"
    DOCUMENT_UPLOAD = "document:upload"
    APPROVAL_DECIDE = "approval:decide"
    RECORD_READ = "record:read"
    DESTINATION_MANAGE = "destination:manage"
    USER_MANAGE = "user:manage"
    AUDIT_READ = "audit:read"
    SYSTEM_READ = "system:read"


ROLES: dict[str, frozenset[Permission]] = {
    "administrator": frozenset(
        {
            Permission.WORKFLOW_EDIT,
            Permission.WORKFLOW_PUBLISH,
            Permission.RECORD_READ,
            Permission.DESTINATION_MANAGE,
            Permission.USER_MANAGE,
            Permission.AUDIT_READ,
            Permission.SYSTEM_READ,
        }
    ),
    "operator": frozenset(
        {
            Permission.WORKFLOW_EDIT,
            Permission.RUN_START,
            Permission.DOCUMENT_UPLOAD,
            Permission.RECORD_READ,
        }
    ),
    "approver": frozenset({Permission.APPROVAL_DECIDE}),
}


def permissions_of(roles: Iterable[str]) -> frozenset[Permission]:
    return frozenset().union(*(ROLES.get(role, frozenset()) for role in roles))
