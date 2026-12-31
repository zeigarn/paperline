"""Sends approved values to a registered destination.

Nobody can guarantee that another system receives a request exactly once: if the answer gets lost,
the sender cannot know if the request arrived. So every attempt of a step carries the same ID and
the same body, and the receiver can recognise a repetition.
"""

import os
import ssl
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx
from pydantic import JsonValue

from paperline.domain.node_types import SendWebhook
from paperline.domain.references import Ref
from paperline.engine.results import Completed, Destination, NodeContext, NodeFailed, canonical_json
from paperline.security import outbound
from paperline.security.signatures import InvalidSecret, sign

# The receiver is busy or has a problem of its own, which can pass. Every 5xx counts, because
# receivers and the systems in front of them use many of these codes. Other errors stay the same.
TRY_AGAIN = {408, 425, 429, *range(500, 600)}


@dataclass(frozen=True)
class WebhookSender:
    allowed_private: tuple[str, ...] = ()
    secrets: Mapping[str, str] = field(default_factory=lambda: os.environ)
    certificates: ssl.SSLContext | None = None

    def __call__(self, context: NodeContext) -> Completed:
        config = context.config
        assert isinstance(config, SendWebhook)
        if context.forbidden:
            raise NodeFailed("NOT_APPROVED", context.forbidden)
        if context.destination is None:
            raise NodeFailed(
                "DESTINATION_NOT_ACTIVE", "The destination of this webhook is not active any more."
            )
        body: dict[str, object] = {
            "type": "workflow.step",
            # No name: somebody could change it between two attempts, and the body must stay equal.
            "workflow_id": str(context.workflow_id),
            "step": context.step_name,
            "run_id": str(context.run_id),
            "data": _approved_data(context, config),
        }
        if context.rerun_of is not None:
            # "Run again" is a new message with a new ID. The receiver can see what it repeats.
            body["rerun_of"] = str(context.rerun_of)
        status = self.send(
            context.destination,
            str(context.node_run_id),
            body,
            context.remaining(),
            before_sending=context.confirm,
        )
        return Completed({"status_code": status})

    def send(
        self,
        destination: Destination,
        message_id: str,
        body: object,
        timeout: float,
        before_sending: Callable[[], None] = lambda: None,
    ) -> int:
        """Returns the status of a success. Raises NodeFailed for everything else."""
        content = canonical_json(body).encode()
        try:
            answer = outbound.post(
                destination.url,
                content,
                self._headers(destination, message_id, content),
                timeout=timeout,
                allowed_private=self.allowed_private,
                certificates=self.certificates,
                before_sending=before_sending,
            )
        except outbound.AddressRefused as error:
            raise NodeFailed("ADDRESS_REFUSED", str(error)) from error
        except outbound.NameNotResolved as error:
            raise NodeFailed("NOT_REACHED", str(error), retryable=True) from error
        except httpx.ConnectError as error:
            if isinstance(_cause(error), ssl.SSLCertVerificationError):
                raise NodeFailed(
                    "CERTIFICATE_INVALID", f"{destination.name} has no valid certificate."
                ) from error
            raise NodeFailed(
                "NOT_REACHED", f"{destination.name} cannot be reached.", retryable=True
            ) from error
        except httpx.ConnectTimeout as error:
            raise NodeFailed(
                "NOT_REACHED", f"{destination.name} cannot be reached.", retryable=True
            ) from error
        except httpx.HTTPError as error:
            # The request was sent, at least in part. It is not known if it had an effect.
            raise NodeFailed(
                "NO_ANSWER",
                f"{destination.name} gave no answer. It may have received the request. The next"
                " attempt has the same ID, so it can recognise the repetition.",
                retryable=True,
            ) from error
        return _judge(answer, destination.name)

    def _headers(self, destination: Destination, message_id: str, content: bytes) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Paperline",
            "Idempotency-Key": message_id,
            "webhook-id": message_id,
        }
        if destination.secret_name is None:
            return headers
        secret = self.secrets.get(destination.secret_name)
        if not secret:
            raise NodeFailed(
                "SECRET_MISSING",
                f"The server has no variable {destination.secret_name}.",
            )
        timestamp = int(time.time())
        try:
            signature = sign(secret, message_id, timestamp, content)
        except InvalidSecret as error:
            raise NodeFailed("SECRET_INVALID", f"{destination.secret_name}: {error}") from error
        return headers | {"webhook-timestamp": str(timestamp), "webhook-signature": signature}


def _approved_data(context: NodeContext, config: SendWebhook) -> dict[str, JsonValue]:
    """Values of an approval come from the payload that the person approved, not from the output of
    the step. Publishing already checks the graph. This is the check at the last moment."""
    data = context.data(config.data)
    for key, value in config.data.items():
        if not isinstance(value, Ref):
            continue
        if not context.needed_approvals.get(key, frozenset()) <= context.approved.keys():
            raise NodeFailed("NOT_APPROVED", f"“{key}” was not approved, so it is not sent.")
        if not value.path.startswith("values."):
            continue
        approved = context.approved.get(value.node_id)
        field_name = value.path.removeprefix("values.")
        if approved is None or field_name not in approved:
            raise NodeFailed("NOT_APPROVED", f"“{key}” was not approved, so it is not sent.")
        data[key] = approved[field_name]
    return data


def _judge(answer: outbound.Answer, name: str) -> int:
    status = answer.status_code
    if 200 <= status < 300:
        return status
    if 300 <= status < 400:
        raise NodeFailed("REDIRECTED", f"{name} answered with a redirect, which is not followed.")
    raise NodeFailed(
        "REFUSED_BY_RECEIVER",
        f"{name} answered with status {status}.",
        retryable=status in TRY_AGAIN,
        retry_after_seconds=_retry_after(answer.headers.get("retry-after")),
    )


def _retry_after(value: str | None) -> float | None:
    """The header has a number of seconds or a date."""
    if value is None:
        return None
    if value.strip().isdecimal():
        return float(value)
    try:
        date = parsedate_to_datetime(value)
    except (ValueError, OverflowError):
        return None
    if date.tzinfo is None:  # written as "-0000", which means UTC
        date = date.replace(tzinfo=UTC)
    return max(0.0, (date - datetime.now(UTC)).total_seconds())


def _cause(error: BaseException) -> BaseException:
    while (inner := error.__cause__ or error.__context__) is not None:
        error = inner
        if isinstance(error, ssl.SSLError):
            break
    return error


def example_body() -> dict[str, JsonValue]:
    """For the button "Send a test"."""
    return {"type": "test", "data": {"message": "This is a test of Paperline."}}
