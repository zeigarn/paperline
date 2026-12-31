# 5. Synchronous code, and more processes for more work

**Situation.** FastAPI supports `async`. A worker mostly waits, for a model or for a network.

**Decision.** The API and the workers use ordinary synchronous code. FastAPI executes such routes in
threads. One worker process does one step at a time. More work needs more processes.

**Why.** The number of parallel steps is small, because a local model answers one or two requests at
a time. One step for each process means that a crash loses one step, that a step that hangs can be
ended together with its process, and that there is no shared state. In asynchronous code, one
forgotten blocking call would stop the renewal of all leases.

**What it costs.** Every worker process has its own memory, and every running request holds a thread and
a database connection. Thousands of open connections are not possible this way, which is also a reason for
[decision 9](0009-polling-in-the-browser.md).
