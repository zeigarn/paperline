# How a workflow is executed

This page is a contract. Each promise has a test, and the last section says where.

## The graph

A workflow is a directed graph without cycles and with exactly one start. Connections begin at a
named output.

| Step | Outputs | Time limit | Attempts | What is tried again |
| --- | --- | --- | --- | --- |
| Manual start, document upload | next | | | |
| Read document | next | 30 s | 1 | nothing: the same file fails again |
| Extract fields, classify | next, no usable answer | 600 s | 2 | model not reachable, model too slow |
| Check rules | all pass, one fails | 5 s | 1 | nothing |
| Branch | one for each case, otherwise | 5 s | 1 | nothing |
| Approval | approved, rejected | none while waiting | 1 | nothing |
| Save record | next | 5 s | 3 | unexpected errors |
| Send webhook | next | 15 s | 5 | network errors, 408, 425, 429 and every 5xx |

Time limit and attempts can be changed for each step in the editor. If a worker disappears, which is
rarely the fault of the step, every step gets at least three attempts.

A setting can use the result of an earlier step: `{"$ref": "nodes.extract.output.total"}`.
Conditions are data and not code. There is no expression language and no `eval`.

### When a workflow cannot be published

- Not exactly one start, a cycle, a step that nothing leads to, or a connection to something that
  does not exist.
- A setting that is not valid, or a reference to a step that does not come before.
- **A webhook could run without a person after a document was read or a model was asked.** All
  approvals are taken out of the graph. If a webhook can still be reached from one of these steps, the
  workflow is refused. This is also true if the webhook would send only a fixed text: that it is sent at
  all already says something about the document.
- **A webhook sends a value that nobody has seen**: a result that can contain something from a model or
  a document, and not the values of an approval. This includes rules and branches that look at such a
  result, because the message "98765.43 is too high" repeats what the model said.
- **A webhook sends a value that can have been rejected.** One live connection starts a step, so a
  second way to the webhook would start it after a "no" too.
- **A rule or a branch chooses the webhook because of such a value.** A branch after the approval that
  looks at the answer of the model, and not at the approved value, would decide without the approver.
- More than 50 steps or 100 connections.

What can still be sent without being shown to somebody: values that a person typed at the start, the
name and the SHA-256 of the uploaded file, and text that is written in the workflow itself. The last one
can be sent on every way that begins with an approval, also after "rejected". So a receiver can learn
which way a run took. The approver sees before the decision which steps can follow a "yes" and which a
"no".

A version that was published before one of these rules existed is checked again. It cannot be started any
more (`VERSION_NOT_SAFE`), and a run that is already waiting does not send (`NOT_APPROVED`).

## States of a step

```mermaid
stateDiagram-v2
  direction LR
  [*] --> pending
  pending --> queued : all inputs decided, one is live
  pending --> skipped : all inputs decided, none is live
  queued --> running : taken by a worker
  running --> succeeded : result accepted
  running --> queued : will be tried again
  running --> failed : no more attempts
  running --> waiting : asks a person
  waiting --> succeeded : decision recorded
```

Every state that is not final can also become `cancelled`.

The state of the run follows from its steps, in this order: cancelled, failed if a step has failed,
running if a step is due or running, waiting if a step waits, otherwise succeeded.

**A rejected request is not a failure.** The process worked and the answer was no. The run continues
at the output "rejected" and succeeds.

### Branches that meet again

When a step ends, the connections of the output it took are live, all its other connections are
dead. A step waits until every incoming connection is decided. It runs if at least one is live,
otherwise it is skipped and its own connections are dead too. As long as no step fails, the result
does not depend on which branch was faster.

If a step fails for good, the run ends at once and open steps are cancelled. Which parallel steps had
already finished then depends on timing.

## One step, from taking to storing

1. **Take it** in a short transaction: `FOR UPDATE SKIP LOCKED` finds one due step that nobody else
   is taking. It gets a new random token and a lease of 30 seconds.
2. **Execute it** without an open transaction. A second thread renews the lease every 10 seconds.
3. **Ask once more before an effect.** A request to a webhook or to a model connects first. Before its first
   byte, the worker renews the lease in the database. If the step was taken over or the run was
   cancelled, it closes the connection and sends nothing.
4. **Store the result** in one transaction: lock the run, compare the token, store the result
   together with a record or a request for approval, plan the next steps, write the log.

Four details carry the correctness:

- **The lock on the run.** If two parallel steps finish at the same moment, each would see the other
  one as unfinished, and nobody would start the step after them. With the lock, the second one sees
  the result of the first.
- **The token.** A worker that was frozen for a minute does not know that it was replaced. Its token
  is not valid any more, so its late result is discarded.
- **The question before the first byte.** Renewing the lease waits for a cancellation or a recovery
  that is happening at the same moment, so the database decides who was first. A worker that woke up
  late finds out before it sends, and not only when it stores.
- **The order of the locks** is always run, then step. Taking and renewing lock only the step, so no
  two transactions wait for each other.

## What is guaranteed

| Question | Answer |
| --- | --- |
| How often is a step executed? | At least once. After a crash it can run again |
| How often is a result accepted? | Once, and only from the worker that holds the lease |
| Can a record be saved twice? | No. It is stored in the same transaction as the result |
| Can a webhook arrive twice? | **Yes.** If a worker dies after sending and before storing, the message is sent again. It can also stand still in the milliseconds between the last question to the database and the first byte. Every attempt has the same `webhook-id` and `Idempotency-Key`, so the receiver can recognise it. Nobody can promise more without the help of the receiver |
| Is a webhook that failed really not received? | **Not always.** After "no answer", the receiver may have acted although the step has failed. The message of the step says so |
| Can a replaced or cancelled worker still send? | Only in the same few milliseconds. A step that was already lost before does not send |
| Is "Run again" the same message? | **No.** It is a new run with a new `webhook-id`. The message contains `rerun_of` with the ID of the earlier run |
| Can the same invoice be paid twice by mistake? | Paperline [asks before it approves a repetition](#the-same-case-a-second-time), but it does not forbid it, and it knows only its own history. The receiver should still check the invoice number |
| Does an open approval survive a restart? | Yes. It has no worker, no lease and no timer |
| Does publishing a new version change active runs? | No. A run keeps the version it started with |
| Is one start request one run? | Yes. The same `Idempotency-Key` with the same content returns the same run |

## When something goes wrong

- **Trying again.** The delay is random between zero and `min(60 s, 2 s × 2^attempt)`. Without the
  random part, everything that failed together would come back together. `Retry-After` of a receiver
  is respected up to five minutes.
- **A lost worker counts as an attempt**, but at least three are allowed. Without a limit, a document
  that crashes the worker would be tried forever.
- **Lost work is found** by every worker, every five seconds: steps whose lease has run out follow
  the normal rule for trying again.
- **A step that hangs.** Every network request has one deadline for all of it, also if the other side
  sends one byte after the other. PDF files are read in a child process that can be killed. If a step
  still does not end, also after a cancellation, the process of the worker ends itself. Another
  worker takes over, and Compose starts a new one.
- **Cancelling** is effective at once. A request that is being sent at this moment cannot be called
  back, but its result is discarded. A request that has not begun is not started any more.
- **Stopping a worker** lets it finish its current step.

## Models

1. The answer is always checked again, whatever the provider promised.
2. If it is not valid, there is one more request with the list of problems.
3. If it is still not valid, the step continues at "no usable answer" if something is connected
   there. If not, the run fails. The problem stays visible in both cases.
4. A document that is longer than the context of the model is refused. It is never cut without a
   word.

## An approval belongs to exact values

The values that are shown to the approver are stored as text with their SHA-256. The decision has to
contain this hash, so it cannot be given for other values. The webhook step later takes the values
from this stored text, not from the results of the steps.

## The same case a second time

Two requests belong to the same case if one of these is true:

- Their documents have **the same bytes** (SHA-256). This needs no configuration.
- **The values that identify the case are the same.** The author of a workflow chooses them in the
  settings of the approval, for example the supplier and the invoice number. Only letters and digits are
  compared: "S.r.l." is the same as "SRL". Numbers count by their value: 1250 is the same as 1250.00. So 1/23 and 12/3 count as the same number too, because a
  question too many is better than an invoice that is paid twice. If one of the values is missing, the page says that it could not
  compare.

| The earlier request | What the approver has to do |
| --- | --- |
| was approved, and something was saved, sent or perhaps sent | Confirm exactly this earlier request, and write a reason |
| was approved, and its run is still active | The same |
| was approved, but the run ended and certainly nothing was saved or sent | Nothing. The page shows it |
| was rejected, or waits for a decision | Nothing. The page shows it |

So paying twice by mistake and doing something again on purpose are different: the second one leaves a
name, a time and a reason. Two people who approve the same case at the same moment wait for each other in
the database, and the second one is asked.

Before that, the person who starts a run sees that the file was used before, and "Run again" asks if the
earlier run had an effect.

What this does not find: the same invoice as another file **with another number or supplier**, for example
because the model read it wrongly. Requests from before version 1.0.1 are found only by their file. A
workflow that was published before has no identifying values until somebody chooses them and publishes it
again. **If the identifying values of a workflow are changed later**, or another workflow uses other names
for them, earlier requests are found only by their file too.

## Where the promises are tested

| Promise | Test |
| --- | --- |
| Every run ends, no order of events changes the result | [`test_planner.py`](../backend/tests/domain/test_planner.py), random graphs |
| A killed worker loses nothing | [`test_crashes.py`](../backend/tests/integration/test_crashes.py), real processes |
| A worker that dies while sending repeats the same message | [`test_crashes.py`](../backend/tests/integration/test_crashes.py) |
| Two steps that end together start the next one once | [`test_engine_races.py`](../backend/tests/integration/test_engine_races.py) |
| A late result is discarded | [`test_engine_races.py`](../backend/tests/integration/test_engine_races.py) |
| A worker that was replaced, cancelled or without a database does not start a request | [`test_late_effects.py`](../backend/tests/integration/test_late_effects.py), also with a process that is frozen |
| Two people cannot approve the same case at the same moment without being asked | [`test_repeats.py`](../backend/tests/api/test_repeats.py) |
| A step that hangs ends the worker | [`test_engine_races.py`](../backend/tests/integration/test_engine_races.py) |
| A slow server cannot hold a worker | [`test_deadline.py`](../backend/tests/test_deadline.py) |
| Nothing after a document or a model reaches a webhook without a person | [`test_trust.py`](../backend/tests/domain/test_trust.py), random workflows, and [`test_webhook_node.py`](../backend/tests/test_webhook_node.py) |
| Twenty identical requests create one run | [`test_engine.py`](../backend/tests/integration/test_engine.py) |
| Everything survives a stop of all containers, also of the database | [`check-restart.sh`](../deploy/check-restart.sh), in CI |
