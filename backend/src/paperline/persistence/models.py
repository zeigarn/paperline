"""All tables. Import from here, so that the metadata is always complete."""

from paperline.persistence.audit import AuditEvent
from paperline.persistence.base import Base
from paperline.persistence.destinations import WebhookDestination
from paperline.persistence.documents import AiCall, StoredDocument
from paperline.persistence.execution import (
    ApprovalRequest,
    NodeAttempt,
    NodeRun,
    Record,
    Run,
    RunEvent,
    WorkerSeen,
)
from paperline.persistence.identity import LoginThrottle, User, UserRole, UserSession
from paperline.persistence.workflows import Workflow, WorkflowVersion

__all__ = [
    "AiCall",
    "ApprovalRequest",
    "AuditEvent",
    "Base",
    "LoginThrottle",
    "NodeAttempt",
    "NodeRun",
    "Record",
    "Run",
    "RunEvent",
    "StoredDocument",
    "User",
    "UserRole",
    "UserSession",
    "WebhookDestination",
    "WorkerSeen",
    "Workflow",
    "WorkflowVersion",
]
