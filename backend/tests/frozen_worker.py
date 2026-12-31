"""A worker process that stands still just before it sends. Started by test_late_effects.py."""

import os
import sys

from paperline.engine import worker as engine
from paperline.engine.worker import Worker, WorkerOptions
from paperline.nodes.webhook import WebhookSender
from paperline.persistence.database import make_engine, make_session_factory
from paperline.security import outbound
from tests.engine_support import FAST, HANDLERS


def main() -> None:
    factory = make_session_factory(make_engine(sys.argv[1]))
    look_up = outbound._look_up

    def freeze(*arguments: object) -> list[str]:
        print("frozen", flush=True)
        sys.stdin.readline()
        return look_up(*arguments)  # type: ignore[arg-type]

    outbound._look_up = freeze  # type: ignore[assignment]
    # The heartbeat stands still too. Otherwise the lease would never run out.
    options = WorkerOptions(FAST.lease_seconds, FAST.lease_seconds / 2)
    engine.LeaseKeeper._run = lambda _: None  # type: ignore[method-assign]
    sender = WebhookSender((os.environ["RECEIVER"],))
    Worker(factory, HANDLERS | {"webhook.send": sender}, options).run_once()


main()
