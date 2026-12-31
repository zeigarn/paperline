# 2. A worker holds a step with a lease and a token

**Situation.** A worker can be killed or stand still for a minute. Another one must take over. But
from outside, a dead worker and a slow one look the same.

**Decision.** A step belongs to a worker for 30 seconds. A second thread renews this every 10
seconds. Each time a step is taken, it gets a new random token, and a result is accepted only with
the current token. All times come from the clock of the database.

**Why.** Keeping the database transaction open while a model works would be simpler, but it holds a
connection for minutes, and old row versions cannot be removed for that time. A lease without a
token is not enough: a worker that wakes up late would overwrite the result of its replacement.

**What it costs.**

- After a crash it usually takes between 30 and 40 seconds until a step continues.
- A step can be executed twice. Its result counts once, but **a request to another system may have
  been sent twice**. That is why every webhook has a stable ID.

**Changed in 1.0.1.** The token was checked only when the result was stored. A worker that had been frozen
before its request still sent it, although another one had taken over. Now the lease is renewed after the
connection is open and before the first byte. A few milliseconds remain, and only the receiver can close
them.
