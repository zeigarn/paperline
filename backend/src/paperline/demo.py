"""Demo users, the example workflows and a few runs with the synthetic documents."""

import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from paperline.domain.graph import Edge, Graph, Node, Position
from paperline.engine.runs import read_trigger_input, start_run
from paperline.persistence.audit import audit
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import (
    StoredDocument,
    User,
    UserRole,
    WebhookDestination,
    Workflow,
    WorkflowVersion,
)
from paperline.security.files import save_upload
from paperline.security.passwords import hash_password
from paperline.settings import Settings
from paperline.templates import load_templates

# In Compose, and without it: "paperline demo-receiver"
RECEIVERS = ("receiver:9000", "127.0.0.1:9000")

DEMO_USERS = {
    "administrator": ("admin@paperline.example", "Arno Admin"),
    "operator": ("operator@paperline.example", "Omar Operator"),
    "approver": ("approver@paperline.example", "Alba Approver"),
}

DOCUMENT_RUNS = [
    ("invoice-approval", "invoices/invoice-aurora.pdf"),
    ("invoice-approval", "invoices/invoice-boreal-wrong-total.pdf"),
    ("invoice-approval", "invoices/invoice-manipulated.pdf"),
    ("invoice-approval", "invoices/scan-without-text.pdf"),
    ("contract-details", "contracts/contract-maintenance.pdf"),
    ("contract-details", "contracts/contract-without-end.pdf"),
]

REQUESTS = [
    (
        "Officina Verdi",
        "Hello, since this morning nobody in our office can sign in. The page says that the"
        " session has expired, even after we enter the right password. Can you help us today?",
    ),
    (
        "Studio Quercia",
        "Our last invoice contains the premium plan, but we changed to the basic plan in October."
        " Please send a corrected invoice.",
    ),
    (
        "Hotel Miralago",
        "This is the third time I write about the same problem and nobody answers. If this is not"
        " solved this week we will cancel the contract.",
    ),
    ("Unknown sender", "asdf asdf 12345 ???"),
]


def add_user(session: Session, email: str, name: str, password: str, roles: list[str]) -> User:
    user = User(
        email=email.lower(),
        display_name=name,
        password_hash=hash_password(password),
        roles=[UserRole(role=role) for role in sorted(set(roles))],
    )
    session.add(user)
    session.flush()
    audit(session, None, "user.created", "user", user.id, roles=sorted(set(roles)))
    return user


def seed(factory: SessionFactory, settings: Settings, samples: Path) -> str:
    """Does nothing if there is already a user, so it can be started again without harm."""
    if settings.demo_password is None:
        raise SystemExit("Set PAPERLINE_DEMO_PASSWORD first.")
    password = settings.demo_password.get_secret_value()
    with factory.begin() as session:
        if session.scalar(select(User.id).limit(1)) is not None:
            return "The database already has users. Nothing was changed."
        users = {
            role: add_user(session, email, name, password, [role]).id
            for role, (email, name) in DEMO_USERS.items()
        }
        destination = _add_receiver(session, settings, users["administrator"])
        versions = _publish_templates(session, users["administrator"], destination)
        operator = users["operator"]
        for key, file in DOCUMENT_RUNS:
            document_id = _store(session, settings, samples / file, operator)
            _start(session, versions[key], operator, {}, document_id)
        for customer, message in REQUESTS:
            data: dict[str, object] = {"customer": customer, "message": message}
            _start(session, versions["support-triage"], operator, data, None)
    return "Added three demo users, three workflows and ten runs."


def _add_receiver(session: Session, settings: Settings, admin: UUID) -> UUID | None:
    """Only if the demo receiver is allowed. Without it, every webhook would fail."""
    allowed = settings.webhook_allowed_private_hosts
    receiver = next((host for host in RECEIVERS if host in allowed), None)
    if receiver is None:
        return None
    destination = WebhookDestination(
        name="Demo accounting",
        url=f"http://{receiver}/invoices",
        secret_name="WEBHOOK_SECRET_DEMO",  # noqa: S106 - the name of a variable
        created_by=admin,
    )
    session.add(destination)
    session.flush()
    audit(session, admin, "destination.created", "destination", destination.id)
    return destination.id


def _send_after_saving(graph: Graph, destination: UUID) -> Graph:
    """The example ends with a record. This adds the step that tells the accounting system."""
    save = next(node for node in graph.nodes if node.type == "record.save")
    node = Node(
        id="send",
        type="webhook.send",
        name="Tell accounting",
        config={"destination_id": str(destination), "data": save.config["data"]},
        position=Position(x=save.position.x, y=save.position.y + 165),
    )
    return Graph(
        nodes=[*graph.nodes, node],
        edges=[*graph.edges, Edge(source=save.id, port="out", target=node.id)],
    )


def _publish_templates(
    session: Session, admin: UUID, destination: UUID | None
) -> dict[str, WorkflowVersion]:
    versions = {}
    for template in load_templates():
        source = template.graph
        if destination is not None and template.key == "invoice-approval":
            source = _send_after_saving(source, destination)
        graph = source.model_dump(mode="json")
        workflow = Workflow(
            name=template.name,
            description=template.description,
            draft_graph=graph,
            created_by=admin,
        )
        session.add(workflow)
        session.flush()
        version = WorkflowVersion(
            workflow_id=workflow.id,
            version_number=1,
            graph=graph,
            note="Example workflow",
            published_by=admin,
        )
        session.add(version)
        session.flush()
        audit(session, admin, "workflow.published", "workflow", workflow.id, version=1)
        versions[template.key] = version
    return versions


def _store(session: Session, settings: Settings, path: Path, user: UUID) -> UUID:
    with path.open("rb") as stream:
        saved = save_upload(stream, path.name, settings.storage_dir, settings.max_upload_bytes)
    document = StoredDocument(
        uploaded_by=user,
        filename=saved.filename,
        storage_key=saved.storage_key,
        media_type=saved.media_type,
        size_bytes=saved.size_bytes,
        sha256=saved.sha256,
    )
    session.add(document)
    session.flush()
    return document.id


def _start(
    session: Session,
    version: WorkflowVersion,
    user: UUID,
    data: dict[str, object],
    document_id: UUID | None,
) -> None:
    key = f"demo-{uuid4()}"
    graph = Graph.model_validate(version.graph)
    run, _ = start_run(
        session,
        version,
        started_by=user,
        trigger_output=read_trigger_input(session, graph, data, document_id),
        idempotency_key=key,
        request_hash=hashlib.sha256(key.encode()).digest(),
        document_id=document_id,
    )
    audit(session, user, "run.started", "run", run.id, workflow_id=str(version.workflow_id))
