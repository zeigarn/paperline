"""A worker process that dies at a chosen moment. Started by test_crashes.py."""

import os
import sys
import threading

from sqlalchemy import event
from sqlalchemy.orm import Session

from paperline.engine.results import Completed, NodeContext
from paperline.engine.worker import Worker
from paperline.nodes.webhook import WebhookSender
from paperline.persistence.database import make_engine, make_session_factory
from tests.engine_support import FAST, HANDLERS, save


def main() -> None:
    url, moment = sys.argv[1:]
    factory = make_session_factory(make_engine(url))

    def handler(context: NodeContext) -> Completed:
        result = save(context)
        if moment == "during":
            print("executing", flush=True)
            threading.Event().wait()
        # From here on, the next commit of the main thread is the one that stores the result.
        # The commits of the second thread, which renews the lease, do not count.
        main_thread = threading.get_ident()

        def die(_: Session) -> None:
            if threading.get_ident() == main_thread:
                os._exit(9)

        if moment != "never":
            event.listen(Session, moment, die)
        return result

    handlers = HANDLERS | {"record.save": handler}
    if receiver := os.environ.get("RECEIVER"):
        handlers["webhook.send"] = WebhookSender((receiver,))
    worker = Worker(factory, handlers, FAST)
    while worker.run_once():
        pass


main()
