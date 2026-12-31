"""Command line: `paperline <command>`."""

import argparse


def serve(arguments: argparse.Namespace) -> None:
    import uvicorn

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


def main() -> None:
    parser = argparse.ArgumentParser(prog="paperline")
    commands = parser.add_subparsers(required=True, metavar="command")

    command = commands.add_parser("serve", help="start the API")
    command.add_argument("--host", default="127.0.0.1")
    command.add_argument("--port", type=int, default=8000)
    command.add_argument("--behind-proxy", action="store_true", help="trust X-Forwarded-For")
    command.set_defaults(run=serve)

    arguments = parser.parse_args()
    arguments.run(arguments)
