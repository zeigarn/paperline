"""Connects the node types with the code that executes them."""

from paperline.ai.base import AiProvider
from paperline.engine.results import Handlers
from paperline.nodes.ai import AiNodes
from paperline.nodes.documents import DocumentReader
from paperline.nodes.logic import ask_for_approval, branch, check, save_record
from paperline.nodes.webhook import WebhookSender
from paperline.settings import Settings


def build_handlers(settings: Settings, provider: AiProvider) -> Handlers:
    ai = AiNodes(provider)
    return {
        "document.read": DocumentReader(
            settings.max_document_pages, settings.max_document_characters
        ),
        "ai.extract": ai.extract,
        "ai.classify": ai.classify,
        "validate": check,
        "branch": branch,
        "approval": ask_for_approval,
        "record.save": save_record,
        "webhook.send": WebhookSender(settings.webhook_allowed_private_hosts),
    }
