# 1. PostgreSQL is the queue

**Situation.** Steps have to be handed to workers, tried again and found after a crash. The usual
answer in Python is Celery with Redis or RabbitMQ.

**Decision.** Steps that are due are rows in PostgreSQL. A worker takes one with
`FOR UPDATE SKIP LOCKED`.

**Why.** The state of a run has to be in the database in any case. With a second system, "step A is
done" and "step B is due" are written to two places. A crash between the two loses B or starts it for
nothing, and repairing that needs an outbox table, which is a queue in the database again. In one
transaction the problem does not exist.

It is also one service less to install, to back up and to watch.

**What it costs.**

- Every step needs several transactions. The measured limit on one desktop computer is a few hundred
  steps per second ([testing.md](../testing.md#throughput)). Reading a document with a model takes
  seconds, so the queue is not the limit here.
- Workers ask once per second when there is nothing to do.
- Leases, retries and recovery are our own code and need our own tests.

**When something else is better.** Many thousand short tasks per second, or tasks whose state is not
in this database: a message broker. Workflows that run for months, with many developers and
languages: a product such as Temporal.
