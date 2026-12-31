"""Command line: `paperline <command>`."""

import argparse


def serve(arguments: argparse.Namespace) -> None:
    import uvicorn

    from paperline.security.process import hide_environment

    hide_environment()
    uvicorn.run(
        "paperline.api.app:create_default_app",
        factory=True,
        host=arguments.host,
        port=arguments.port,
        log_config=None,
        proxy_headers=arguments.behind_proxy,
        # Only used behind our own reverse proxy, which overwrites the header.
        forwarded_allow_ips="*" if arguments.behind_proxy else None,
        server_header=False,
    )


def receive(arguments: argparse.Namespace) -> None:
    from paperline.receiver import serve_receiver

    serve_receiver(arguments.host, arguments.port)


def work(_: argparse.Namespace) -> None:
    import signal
    import threading

    from paperline.ai.factory import make_provider
    from paperline.engine.presence import Presence
    from paperline.engine.worker import Worker, WorkerOptions
    from paperline.logs import configure_logging
    from paperline.nodes.registry import build_handlers
    from paperline.persistence.database import make_engine, make_session_factory
    from paperline.security.process import hide_environment
    from paperline.settings import get_settings

    hide_environment()
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = make_engine(settings.database_url.get_secret_value(), pool_size=3)
    options = WorkerOptions(
        lease_seconds=settings.lease_seconds,
        heartbeat_seconds=settings.heartbeat_seconds,
        poll_seconds=settings.poll_seconds,
        recovery_seconds=settings.recovery_seconds,
        timeout_grace_seconds=settings.timeout_grace_seconds,
    )
    factory = make_session_factory(engine)
    provider = make_provider(settings)

    def describe_ai() -> dict[str, object]:
        status = provider.status()
        return {
            "ai_provider": provider.name,
            "ai_model": provider.model,
            "ai_available": status.available,
            "ai_detail": status.detail,
        }

    worker = Worker(
        factory,
        build_handlers(settings, provider),
        options,
        storage_dir=settings.storage_dir,
        name=settings.worker_name,
    )
    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stop.set())
    with Presence(factory, worker.id, describe_ai):
        worker.run(stop)


def create_user(arguments: argparse.Namespace) -> None:
    """The first administrator. Everybody else can be added in the application."""
    import getpass

    from paperline.demo import add_user
    from paperline.persistence.database import make_engine, make_session_factory
    from paperline.security.passwords import SHORTEST
    from paperline.settings import get_settings

    password = getpass.getpass(f"Password (at least {SHORTEST} characters): ")
    if len(password) < SHORTEST or password != getpass.getpass("Repeat the password: "):
        raise SystemExit("The passwords are different or too short.")
    engine = make_engine(get_settings().database_url.get_secret_value())
    with make_session_factory(engine).begin() as session:
        add_user(session, arguments.email, arguments.name, password, arguments.role)
    print(f"Created {arguments.email}.")


def seed_demo(arguments: argparse.Namespace) -> None:
    from pathlib import Path

    from paperline.demo import seed
    from paperline.persistence.database import make_engine, make_session_factory
    from paperline.settings import get_settings

    settings = get_settings()
    engine = make_engine(settings.database_url.get_secret_value())
    print(seed(make_session_factory(engine), settings, Path(arguments.samples)))


def check_storage(arguments: argparse.Namespace) -> None:
    """Shows files that belong to no document. Deletes them only if it is told to."""
    from paperline import maintenance
    from paperline.persistence.database import make_engine, make_session_factory
    from paperline.settings import get_settings

    settings = get_settings()
    engine = make_engine(settings.database_url.get_secret_value())
    with make_session_factory(engine)() as session:
        try:
            report = maintenance.check_storage(
                session, settings.storage_dir, arguments.older_than_hours
            )
        except ValueError as error:
            raise SystemExit(str(error)) from error
        for path in report.orphans:
            print(f"no document: {path.name}, {path.stat().st_size} bytes")
        for document in report.lost:
            print(f"no file: document {document}")
        print(
            f"{len(report.orphans)} old files without a document, {report.recent} newer ones,"
            f" {report.unknown} other files, {len(report.lost)} documents without a file."
        )
        if arguments.delete:
            print(f"Deleted {maintenance.delete_orphans(session, report)} files.")
        elif report.orphans:
            print("Nothing was deleted. Make a backup, then repeat this with --delete.")
    if report.lost:
        raise SystemExit(1)


def openapi(_: argparse.Namespace) -> None:
    """The API description, from which the types of the frontend are generated."""
    import json

    from pydantic import SecretStr

    from paperline.api.app import create_app
    from paperline.persistence.database import make_engine, make_session_factory
    from paperline.settings import Settings

    url = "postgresql+psycopg://"  # never connected
    app = create_app(Settings(database_url=SecretStr(url)), make_session_factory(make_engine(url)))
    print(json.dumps(app.openapi(), indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(prog="paperline")
    commands = parser.add_subparsers(required=True, metavar="command")

    command = commands.add_parser("serve", help="start the API")
    command.add_argument("--host", default="127.0.0.1")
    command.add_argument("--port", type=int, default=8000)
    command.add_argument("--behind-proxy", action="store_true", help="trust X-Forwarded-For")
    command.set_defaults(run=serve)

    command = commands.add_parser("worker", help="execute workflows")
    command.set_defaults(run=work)

    command = commands.add_parser("demo-receiver", help="receive the webhooks of the demo")
    command.add_argument("--host", default="127.0.0.1")
    command.add_argument("--port", type=int, default=9000)
    command.set_defaults(run=receive)

    command = commands.add_parser("create-user", help="add a user, for example the first one")
    command.add_argument("--email", required=True)
    command.add_argument("--name", required=True)
    command.add_argument(
        "--role",
        action="append",
        required=True,
        choices=["administrator", "operator", "approver"],
        help="can be repeated",
    )
    command.set_defaults(run=create_user)

    command = commands.add_parser("seed-demo", help="add demo users, workflows and runs")
    command.add_argument("--samples", default="../samples", help="folder with sample documents")
    command.set_defaults(run=seed_demo)

    command = commands.add_parser(
        "check-storage", help="find stored files without a document, and the other way round"
    )
    command.add_argument("--older-than-hours", type=float, default=24)
    command.add_argument(
        "--delete", action="store_true", help="delete the files without a document"
    )
    command.set_defaults(run=check_storage)

    command = commands.add_parser("openapi", help="print the OpenAPI description")
    command.set_defaults(run=openapi)

    arguments = parser.parse_args()
    arguments.run(arguments)
