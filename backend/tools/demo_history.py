"""Fills a demo installation with a month of runs, so that the overview has something to show.

Every run is real: it is started through the API, executed by a worker and decided by the demo
approver. Afterwards the finished runs are moved to earlier days. Only the date changes, all
durations stay as they were measured. Never use this on a database with real data.

    python tools/demo_history.py --url http://localhost:8088

It needs a running application with demo data, a worker, PAPERLINE_DATABASE_URL and
PAPERLINE_DEMO_PASSWORD.
"""

import argparse
import random
import time
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import httpx
from sqlalchemy import text

from paperline.demo import DEMO_USERS, DOCUMENT_RUNS, REQUESTS
from paperline.persistence.database import make_engine
from paperline.settings import get_settings

NAMES = {"invoice-approval": "Invoice approval", "contract-details": "Contract details"}
SAMPLES = Path(__file__).parents[2] / "samples"
# The files and requests of the demo, with those that end well more often
FILES = [*DOCUMENT_RUNS[:3] * 2, DOCUMENT_RUNS[0], DOCUMENT_RUNS[3], *DOCUMENT_RUNS[4:] * 2]
BUSY = (6, 7, 5, 6, 4, 1, 1)  # Monday to Sunday

# Table and the condition that finds the rows of one run
OF_RUN = {
    "workflow_runs": "id = :run",
    "node_runs": "run_id = :run",
    "node_attempts": "node_run_id IN (SELECT id FROM node_runs WHERE run_id = :run)",
    "approval_requests": "node_run_id IN (SELECT id FROM node_runs WHERE run_id = :run)",
    "records": "node_run_id IN (SELECT id FROM node_runs WHERE run_id = :run)",
    "run_events": "run_id = :run",
}
TIMES = {
    "workflow_runs": ["created_at", "finished_at"],
    "node_runs": ["available_at", "started_at", "finished_at"],
    "node_attempts": ["started_at", "finished_at"],
    "approval_requests": ["created_at", "decided_at"],
    "records": ["created_at"],
    "run_events": ["created_at"],
}


def sign_in(url: str, role: str, password: str) -> httpx.Client:
    # Windows waits two seconds for "localhost", because it tries IPv6 first.
    address = url.replace("//localhost", "//127.0.0.1")
    client = httpx.Client(base_url=f"{address}/api/v1", headers={"Origin": url}, timeout=30)
    body = {"email": DEMO_USERS[role][0], "password": password}
    client.post("/auth/login", json=body).raise_for_status()
    return client


def start(operator: httpx.Client, workflows: dict[str, str], choice: random.Random) -> None:
    body: dict[str, object] = {}
    if choice.random() < 0.6:
        key, file = choice.choice(FILES)
        workflow = workflows[NAMES[key]]
        with (SAMPLES / file).open("rb") as stream:
            uploaded = operator.post("/documents", files={"file": (Path(file).name, stream)})
        uploaded.raise_for_status()
        body["document_id"] = uploaded.json()["id"]
    else:
        workflow = workflows["Support request triage"]
        customer, message = choice.choice(REQUESTS)
        body["input"] = {"customer": customer, "message": message}
    headers = {"Idempotency-Key": uuid4().hex}
    operator.post(f"/workflows/{workflow}/runs", json=body, headers=headers).raise_for_status()


def wait_until_quiet(client: httpx.Client) -> None:
    for _ in range(600):
        if not client.get("/runs", params={"status": "running"}).json()["items"]:
            return
        time.sleep(0.2)
    raise SystemExit("The runs do not finish. Is a worker running?")


def requests_of(approver: httpx.Client) -> Iterator[dict[str, object]]:
    while items := approver.get("/approvals", params={"limit": 100}).json()["items"]:
        yield from items


def decide_all(approver: httpx.Client, choice: random.Random) -> None:
    for item in requests_of(approver):
        detail = approver.get(f"/approvals/{item['id']}").json()
        body = {"decision": "approved", "payload_hash": detail["payload_hash"]}
        if choice.random() < 0.15:
            body |= {"decision": "rejected", "comment": "The values do not match the document."}
        approver.post(f"/approvals/{item['id']}/decision", json=body).raise_for_status()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8088")
    parser.add_argument("--days", type=int, default=30)
    arguments = parser.parse_args()
    settings = get_settings()
    if settings.demo_password is None:
        raise SystemExit("Set PAPERLINE_DEMO_PASSWORD first.")
    password = settings.demo_password.get_secret_value()
    operator = sign_in(arguments.url, "operator", password)
    approver = sign_in(arguments.url, "approver", password)
    workflows = {item["name"]: item["id"] for item in operator.get("/workflows").json()}
    choice = random.Random(7)  # noqa: S311 - the same history every time

    engine = make_engine(settings.database_url.get_secret_value())
    with engine.connect() as connection:
        today = connection.execute(text("SELECT now()")).scalar_one()
    wait_until_quiet(operator)
    decide_all(approver, choice)
    dates = []
    for back in range(arguments.days - 1, 0, -1):
        most = BUSY[(today - timedelta(days=back)).weekday()]
        dates += [back] * choice.randint(most // 2, most)
    for number, _ in enumerate(dates):
        start(operator, workflows, choice)
        if number % 20 == 19:
            wait_until_quiet(operator)
            decide_all(approver, choice)
    wait_until_quiet(operator)
    decide_all(approver, choice)
    wait_until_quiet(operator)

    with engine.begin() as connection:
        runs = connection.execute(text("SELECT id FROM workflow_runs ORDER BY id")).scalars().all()
        # The demo data has a few runs of its own. They become the oldest ones.
        moves = [arguments.days - 1] * (len(runs) - len(dates)) + dates
        connection.execute(text("ALTER TABLE run_events DISABLE TRIGGER USER"))
        for run, back in zip(runs, moves, strict=True):
            for table, columns in TIMES.items():
                changes = ", ".join(f"{column} = {column} - :move" for column in columns)
                statement = f"UPDATE {table} SET {changes} WHERE {OF_RUN[table]}"  # noqa: S608
                connection.execute(text(statement), {"run": run, "move": timedelta(days=back)})
        connection.execute(text("ALTER TABLE run_events ENABLE TRIGGER USER"))

    for _ in range(7):
        start(operator, workflows, choice)
    wait_until_quiet(operator)
    print(f"Added {len(dates) + 7} runs. {len(runs)} finished runs were moved to earlier days.")


if __name__ == "__main__":
    main()
