# API

The interface uses the same public API that is described here. The complete description is
[`openapi.json`](openapi.json). A running installation shows it at `/api/docs`, without loading
anything from another server.

## Conventions

**Signing in** sets a session cookie. A changing request must come from an allowed origin, so a
client that sends an `Origin` header has to use one of `PAPERLINE_ALLOWED_ORIGINS`.

**Errors** have the form of [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457). `code` is stable, the
text can change. `issues` says where a problem is.

```json
{
  "type": "about:blank",
  "title": "The request is not valid.",
  "status": 422,
  "code": "INVALID_REQUEST",
  "request_id": "e42bc5d6-ba38-43cd-a764-700f4e63db3e",
  "issues": [{ "path": ["body", "name"], "message": "Field required" }]
}
```

**Starting a run** needs an `Idempotency-Key`. The same key with the same content returns the same
run. The same key with other content is a `409`.

**Saving a draft** needs `If-Match` with the revision that was read. If somebody else has saved in
between, the answer is `412` and nothing is overwritten.

**Deciding a request** needs the `payload_hash` of the request that was read. If `similar` contains requests
with `needs_confirmation`, an approval also needs their IDs in `confirmed_repeats` and a `comment`. If an ID is
missing, the answer is a `409` with the code `REPEATED_CASE`, also if the other request was approved only a
moment ago. Without a comment it is `REPEAT_NEEDS_REASON`.

**Uploading a document** always stores it. `used_in` of the answer lists the runs that used a file with the
same bytes.

**Lists** have a cursor: pass `next_cursor` as `cursor` to get the next page. Page numbers would skip
or repeat rows while new runs arrive.

## An example

```bash
url=http://localhost:8088/api/v1

curl -c cookies -H 'Content-Type: application/json' -H 'Origin: http://localhost:8088' \
  -d '{"email":"operator@paperline.example","password":"paperline-demo-2026"}' $url/auth/login

curl -b cookies $url/workflows

curl -b cookies -H 'Content-Type: application/json' -H 'Origin: http://localhost:8088' \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"input":{"customer":"Studio Quercia","message":"Please send a corrected invoice."}}' \
  $url/workflows/WORKFLOW_ID/runs

curl -b cookies $url/runs/RUN_ID
```

## Routes

All paths begin with `/api/v1`.

| Route | Who |
| --- | --- |
| `GET /health/live`, `GET /health/ready` | everybody |
| `POST /auth/login` | everybody, slowed down after failures |
| `POST /auth/logout`, `GET /auth/me`, `POST /auth/password` | signed in |
| `GET /node-types`, `GET /workflows`, `GET /workflows/{id}`, `GET /workflows/{id}/versions[/{number}]` | signed in |
| `GET /workflow-templates`, `POST /workflows`, `PATCH /workflows/{id}` | operator, administrator |
| `GET /workflows/{id}/draft`, `PUT /workflows/{id}/draft`, `POST /workflows/{id}/draft/validate` | operator, administrator |
| `POST /workflows/{id}/versions` | administrator |
| `POST /documents` | operator |
| `GET /documents/{id}`, `GET /documents/{id}/content` | signed in |
| `POST /workflows/{id}/runs`, `POST /runs/{id}/cancel`, `POST /runs/{id}/rerun` | operator |
| `GET /runs`, `GET /runs/{id}`, `GET /runs/{id}/events` | signed in |
| `GET /approvals`, `GET /approvals/{id}`, `POST /approvals/{id}/decision` | approver |
| `GET /records`, `GET /records/collections` | operator, administrator |
| `GET /metrics/overview`, `GET /metrics/steps` | signed in |
| `GET /destinations` | operator, administrator |
| `POST /destinations`, `PATCH /destinations/{id}`, `POST /destinations/{id}/test` | administrator |
| `GET /users`, `POST /users`, `PATCH /users/{id}` | administrator |
| `GET /audit-events`, `GET /system/status` | administrator |

The same table exists as a [test](../backend/tests/api/test_authorization.py) that calls every route
with every role.

## Receiving webhooks

A webhook is a `POST` with JSON. `data` has the values that are set in the step:

```json
{
  "type": "workflow.step",
  "workflow_id": "01a2c9ea-4a6e-7c1e-9c8a-2f6c3c7c2b11",
  "step": "Tell accounting",
  "run_id": "01a2c9ea-9c61-7d0a-8a3e-5b8e9f0a1c22",
  "data": { "invoice_number": "2026/0147", "total_amount": "2056.31" }
}
```

It has these headers:

| Header | Content |
| --- | --- |
| `webhook-id` | The ID of the message. It is the same in every attempt |
| `webhook-timestamp` | When this attempt was sent, in seconds since 1970 |
| `webhook-signature` | `v1,` and the signature, if the destination has a key |
| `Idempotency-Key` | The same value as `webhook-id` |

A receiver should:

1. Check the signature over `{id}.{timestamp}.{body}` with HMAC-SHA256. The libraries of
   [Standard Webhooks](https://www.standardwebhooks.com) do this.
2. Refuse messages that are older than five minutes.
3. Store the `webhook-id` together with its own change, and answer 200 to a message that it already
   knows.
4. Answer within 15 seconds.
5. If the message contains `rerun_of`, somebody started an earlier run again. This is a new message with a new
   `webhook-id`. Look for the earlier one before you book or pay something.
6. Have a rule of its own for what may happen only once, for example one payment for each supplier and
   invoice number. Paperline warns the approver, but it cannot know what happened elsewhere.

[`receiver.py`](../backend/src/paperline/receiver.py) is a small example.
