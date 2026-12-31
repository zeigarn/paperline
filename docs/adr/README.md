# Decisions

Each file is one decision: why it was necessary, what was chosen, what it costs, and when another
choice would be better.

| | Decision |
| --- | --- |
| [1](0001-postgresql-as-the-queue.md) | PostgreSQL is the queue. No Redis, no Celery, no workflow product |
| [2](0002-leases-with-a-token.md) | A worker holds a step with a lease and a token |
| [3](0003-graphs-as-json-in-fixed-versions.md) | A graph is one JSON document, a published version never changes |
| [4](0004-a-person-before-every-webhook.md) | The answer of a model cannot reach a webhook without a person |
| [5](0005-processes-instead-of-async.md) | Synchronous code, more throughput with more processes |
| [6](0006-sessions-in-the-database.md) | Sessions in the database, no JWT |
| [7](0007-two-providers-behind-one-interface.md) | Local models and stored answers behind one interface |
| [8](0008-registered-webhook-destinations.md) | Webhooks go only to registered destinations |
| [9](0009-polling-in-the-browser.md) | The browser asks again, there is no push channel |
