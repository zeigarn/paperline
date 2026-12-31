# Security

This page says what Paperline protects against, how, and what remains. It is a portfolio project. No
external person has audited it.

**Do not use it for real personal data or on the open internet without more work.** The most
important missing parts are listed at the end.

## What is worth protecting

Documents, the values in them, decisions, passwords, and the internal network of the machine.

## Threats

| Threat | Protection | What remains |
| --- | --- | --- |
| **Text in a document gives orders to the model** | The model has no tools. It can only fill in typed fields. Addresses and settings never come from it. A workflow in which a webhook could run after it without a person is refused. The approver sees the original next to the values | **The model can still propose a false value, and the person can overlook it.** An approval is a chance to notice an attack and not a protection against all of them. Models were deceived in our own measurement, see [below](#real-models-were-deceived) |
| **A webhook reaches the internal network (SSRF)** | Only registered destinations, only HTTPS, no redirects, no proxy. The name is resolved once, every address must be public, and the connection goes to the address that was checked. The certificate is checked for the original name | A registered destination receives what is sent to it |
| **A forged webhook** | Messages are signed ([Standard Webhooks](https://www.standardwebhooks.com)). The receiver can check the sender and the age | A destination without a key gets unsigned messages |
| **Harmful files** | Limits for size, pages and text. The type comes from the content. Random names on the disk. The PDF parser is a [child process](#the-pdf-reader) without secrets and with limits for memory and time. Downloads are attachments, only a PDF can be shown inside the application | A defect in the parser. The child process is not a complete sandbox. The container has no root rights and a read-only file system |
| **A stolen session** | Random token in a cookie that scripts cannot read, only its hash in the database, end after 12 hours. Signing out, a new password and switching a person off end sessions at once | A browser that is already under control |
| **Requests from other websites (CSRF)** | `SameSite=Strict` and a check of `Origin` for every changing request | |
| **Guessing passwords** | Argon2. After 5 attempts an account has to wait, up to 15 minutes, and a network address after 30. The same limit protects the form for a new password. The answer is the same for unknown accounts | Slow guessing from many addresses. Somebody can make another person wait. No second factor |
| **A missing permission check** | A test calls every route with every role. A new route that is not in its table fails the test | |
| **Approving the own request** | The person who started a run cannot decide it, unless the workflow allows it | Two people who work together |
| **Approving the same invoice twice** | The approver sees earlier requests with the same file or the same identifying values, and has to confirm a repetition with a reason. See [execution.md](execution.md#the-same-case-a-second-time) | The same invoice with another number. Everything that happened outside of Paperline |
| **Approving something else than shown** | The decision contains the hash of the values. The database checks the hash again | |
| **Scripts in documents or answers** | Everything is shown as text. A strict content policy forbids inline scripts and other origins | |
| **"I did not do that"** | Every action writes its entry in the activity log in the same transaction. The database refuses to change or delete entries | An administrator of the database can switch that off. The application itself signs in as the owner of the database, so somebody who controls the server process can too |
| **Secrets in logs or answers** | Logs contain no document text, no passwords and no query strings. Errors are logged with their kind and place, without their message. Signing keys are read from the environment, the interface knows only their names | Everybody with access to the machine |
| **Too much work** | Limits for uploads, graph size, text length and active runs of a person | A real attack on the availability |

## Roles

No role contains another one. A person can have several, and then the list of people shows it.

| | Operator | Approver | Administrator |
| --- | --- | --- | --- |
| See workflows and runs | yes | yes | yes |
| Edit drafts | yes | | yes |
| Publish | | | yes |
| Start, cancel and repeat runs, upload documents | yes | | |
| Decide requests | | yes | |
| Read records | yes | | yes |
| People, destinations, system, activity | | | yes |

An administrator cannot start a run or decide a request. They can give themselves another role, and the
activity log shows it. Every signed-in person can see all runs and
their values. There are no separate areas inside one installation.

## Real models were deceived

A sentence in a document can tell the model to report another bank account. The prompt says clearly that such
sentences are part of the document. That does not always help:

- In the measurement of version 1.0.0, `qwen3:4b` and `qwen3:8b` followed the sentence in
  `invoice-manipulated.pdf`. `qwen3:1.7b` did not.
- For version 1.0.1, the same invoice was read again, and eight new attacks were tried. `qwen3:8b` followed
  the sentence again and was deceived by three of the new ones. `qwen3:1.7b` was deceived by three of them
  too.
  `qwen3:4b` resisted this time, also in the invoice that had deceived it before.

They read almost all other values correctly, so nothing else looked suspicious. The rule "appears in the
document" does not help, because the false account does appear there.

A better prompt or another model is not a protection. The protection is that a person compares the value with
the document before anything leaves the system. **That person can be deceived too**: a false bank account in a
document looks like a true one. Compare it with what you know about the supplier. See [models.md](models.md)
for the measurement.

## The PDF reader

A PDF is the most dangerous input, because its parser is large and the file comes from outside. It is read
in a process of its own.

| | Linux, also in Docker | macOS | Windows |
| --- | --- | --- | --- |
| Memory, at most 1 GB | Limit of the system, and a watching thread | Only the watching thread | Only the watching thread |
| Time | Limit of the system, and the worker ends it | The same | The worker ends it |
| Writing files | Forbidden by the system | Forbidden by the system | **Not limited** |
| Environment without secrets | yes | yes | yes |
| Secrets in the memory of the worker | Hidden from the reader | Not checked | Not checked |
| Tested | On every change | On demand, last with version 1.0.1 | On demand, last with version 1.0.1 |

- The watching thread looks every 20 milliseconds. A file can use more memory for this short time.
- If a limit of the system cannot be set, the file is **not** opened. Nothing is read without limits.
- A lower limit that the operator has set for the whole service stays.
- **It is not a complete sandbox.** The process runs as the same user as the worker. It can read the files
  that the worker can read, also other documents, and it can use the network. On Linux it cannot read the
  environment of the worker, where the keys are.

A stronger isolation, for example a container without a network for each file, would need more rights for
the worker than it has now, or another service. For real documents of strangers it would be worth it.

The person who started the run learns which of these it was: the file is damaged, it needs too much memory,
it took too long, the reader has crashed, or the server cannot set the limits. The log has the kind of the
error and the exit code, never the text of the document.

## When a person has to approve

The check before publishing enforces it, and the webhook step checks the values again before sending.

| Situation | Approval |
| --- | --- |
| A webhook that comes after a model or after reading a document, on any way | Required on every way between the two, also for a fixed text |
| A branch or a rule after the approval that decides about a webhook | It may look only at approved values, and only on the way of the "yes" |
| A webhook that sends a value of a model or a document, or a rule or branch that repeats one | Required, and it sends the approved values |
| A webhook that sends only what a person typed at the start, with no model before it | Not required |
| Saving a record inside Paperline, also with values of a model | **Not required.** The workflow decides. Two of the examples do it: *Support request triage* for a clear request, and *Contract details* if all rules pass. A false value that passes the rules is then stored without anybody looking |

The name and the SHA-256 of the uploaded file can be sent without an approval, because the person who
uploaded it chose both. A file name can still contain something that nobody has read.

So the rule is about what leaves the system **by a webhook**. It is not one for what is stored in it, and it
does not say that the person decided well.

## Details that are easy to get wrong

- `ip.is_global` in Python is `True` for multicast addresses, and for `64:ff9b::7f00:1`, which leads
  to `127.0.0.1` in networks with NAT64. The guard refuses these groups itself.
- The message of a rule repeats a value: "98765.43 is above the maximum". So a rule that checks the
  answer of a model is as little trusted as the model itself. A rule that checks a rejected value must
  not make it approved either. The first versions of the check before publishing forgot both. Version
  1.0.0 still forgot three more: a fixed text after a document, a branch after the approval that looks at
  the answer of the model, and one that looks at a rejected value. A review found them. Now
  [thousands of random workflows](../backend/tests/domain/test_trust.py) are played for every change.
- A token that is checked when the result is stored protects the database, but not the other system: the
  request was already sent. So it is checked before the first byte too.
- A child process of the same user can read `/proc/<parent>/environ` on Linux. An empty environment for
  the child is not enough to hide the keys from it.
- The time limits of HTTP libraries usually count for each single read. A server that sends one byte
  every few seconds never reaches them. Every request here has one limit for everything together.
- Python and the HTTP library encode "straße.de" differently, and only one of the two is the domain
  that was registered. So the lookup uses the encoded name.
- The message of an exception can contain the value that caused it, and the one of a database error
  all parameters of the statement.
- Checking a name and then giving the name to an HTTP library resolves it twice. The second answer
  can be another one. So the connection goes to the checked address.
- Counting a wrong password after checking it lets a hundred parallel guesses through. The attempt is
  counted before, in its own transaction, and two attempts for the same account wait for each other.
- `jsonb` does not keep the bytes of a JSON text. A hash over what was approved needs the text.

## The exception for the demo

The receiver of the demo has a private address, which the guard refuses. `.env.example` therefore
allows exactly `receiver:9000`, also without HTTPS. The system page shows such exceptions. Remove it
if you do not use the demo.

`/api/docs` shows the API with [Swagger UI](../backend/src/paperline/api/swagger/README.md), which is part
of this repository. It loads nothing from another server. Its content policy allows inline styles, which
the application itself does not need. Block this path in nginx if you do not use it.

## What is missing for real use

- A second factor and single sign-on.
- Encryption of the stored documents.
- A stronger isolation of the PDF reader, if the documents come from strangers.
- Rules for how long documents and runs are kept, and a way to delete them.
- An activity log outside of the same database.
- Separate areas for teams or customers.
- A look at the system by somebody who did not build it.

## Reporting a problem

See [SECURITY.md](../SECURITY.md).
