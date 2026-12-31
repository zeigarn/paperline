# Running Paperline

## Requirements

Docker with Compose 2.24 or newer. For a real model also [Ollama](https://ollama.com) on the same
machine or in the same network.

## Without the demo

```bash
cp .env.example .env
```

Change in `.env`:

| Setting | Value |
| --- | --- |
| `POSTGRES_PASSWORD` | your own, before the first start |
| `PAPERLINE_AI_PROVIDER` | `ollama` |
| `PAPERLINE_WEBHOOK_ALLOWED_PRIVATE_HOSTS`, `WEBHOOK_SECRET_DEMO` | empty |
| `PAPERLINE_DEMO_PASSWORD` | empty |

```bash
docker compose up --build --detach
docker compose run --rm api paperline create-user \
  --email you@company.example --name "Your Name" --role administrator
```

The second command asks for the password. Everybody else can be added in the application under
Settings, People.

### Ollama in Docker Desktop or on Linux

The containers reach Ollama at `http://host.docker.internal:11434`. With Docker Desktop this works at
once. On Linux, Ollama listens only on `127.0.0.1` at first. Set `OLLAMA_HOST` to the address of the
Docker bridge, usually `172.17.0.1`. Do not use `0.0.0.0` without a firewall, because Ollama has no
password.

For another address set `PAPERLINE_CONTAINER_OLLAMA_URL`.

## With HTTPS

Compose opens the port only on `127.0.0.1`. Put a reverse proxy with a certificate in front of it,
and set:

```bash
PAPERLINE_ALLOWED_ORIGINS=https://paperline.company.example
PAPERLINE_COOKIE_SECURE=true
```

nginx in the `web` container sees the address of your proxy and not of the visitor. The limit for
wrong passwords from one address then counts for all people together. Configure
[`real_ip`](https://nginx.org/en/docs/http/ngx_http_realip_module.html) for your proxy in
`frontend/deploy/nginx.conf`.

## Webhooks

1. Create a key: `echo "whsec_$(openssl rand -base64 32)"`
2. Write it to `webhook-secrets.env`, one line for each destination:
   `WEBHOOK_SECRET_ACCOUNTING=whsec_...`
3. Restart: `docker compose up --detach`
4. Register the destination under Settings, Destinations, with the name of the variable, and send a
   test message.

[api.md](api.md#receiving-webhooks) says what the receiver has to do.

## All settings

Compose passes the settings that are marked. For another one, add a line in `compose.yaml`.

| Variable | Default | In Compose | Meaning |
| --- | --- | --- | --- |
| `PAPERLINE_DATABASE_URL` | required | from the password | `postgresql+psycopg://…` |
| `PAPERLINE_STORAGE_DIR` | `var/documents` | a volume | Folder with the uploaded documents |
| `PAPERLINE_ALLOWED_ORIGINS` | `http://localhost:8088` | yes | Addresses of the application, separated by commas |
| `PAPERLINE_COOKIE_SECURE` | `true` | yes | `false` only without HTTPS |
| `PAPERLINE_SESSION_HOURS` | 12 | | How long somebody stays signed in |
| `PAPERLINE_MAX_UPLOAD_BYTES` | 10485760 | | nginx has its own limit of the same size |
| `PAPERLINE_MAX_DOCUMENT_PAGES` | 50 | | |
| `PAPERLINE_MAX_DOCUMENT_CHARACTERS` | 200000 | | |
| `PAPERLINE_MAX_ACTIVE_RUNS_PER_USER` | 100 | | |
| `PAPERLINE_AI_PROVIDER` | `ollama` | yes | `ollama` or `mock` |
| `PAPERLINE_OLLAMA_URL` | `http://localhost:11434` | see above | |
| `PAPERLINE_OLLAMA_MODEL` | `qwen3:8b` | yes | Has to be loaded with `ollama pull` |
| `PAPERLINE_OLLAMA_CONTEXT_TOKENS` | 16384 | yes | More needs more memory |
| `PAPERLINE_WORKER_NAME` | host name | | Appears in the history of a run |
| `PAPERLINE_LEASE_SECONDS` | 30 | | Time until lost work is taken by another worker |
| `PAPERLINE_HEARTBEAT_SECONDS` | 10 | | Must be clearly shorter than the lease |
| `PAPERLINE_POLL_SECONDS` | 1 | | Pause when there is no work |
| `PAPERLINE_RECOVERY_SECONDS` | 5 | | How often lost work is searched |
| `PAPERLINE_TIMEOUT_GRACE_SECONDS` | 15 | | After the time limit of a step, until the worker ends itself |
| `PAPERLINE_WEBHOOK_ALLOWED_PRIVATE_HOSTS` | empty | yes | Exact exceptions, `host:port` |
| `PAPERLINE_LOG_LEVEL` | `INFO` | yes | `DEBUG` also writes the messages of errors, which can repeat values of a document |
| `WEBHOOK_SECRET_…` | | `webhook-secrets.env` | Signing keys |

## More workers

```bash
docker compose up --detach --scale worker=4
```

Workers need no configuration to work together. More of them do not make one model faster: look at
the time that steps wait for a worker on the overview before you add some.

## Looking after it

- **Settings, System** shows the workers, the model, the queue and the storage.
- `GET /api/v1/health/ready` answers 200 if the API and its database work.
- Logs are lines of JSON on the standard output, with the ID of the request or of the run. They
  contain no document text.

## Backup

A backup needs the database **and** the documents. The scripts need Bash. On Windows use Git Bash or
WSL, because PowerShell can damage binary data that is written to a file.

```bash
deploy/backup.sh ../paperline-backup
```

The folder contains everything that is worth protecting, without encryption. Keep it accordingly.
`.env` and `webhook-secrets.env` are not part of it.

Restoring works only into an empty installation. It never overwrites existing data:

```bash
deploy/restore.sh ../paperline-backup
docker compose up --detach
```

CI makes a backup, deletes everything, restores it and compares the result.

Steps that were running at the time of the backup are executed again. A webhook can then arrive a
second time, with the same ID.

## Updating

```bash
git pull
docker compose build
docker compose stop api worker
docker compose up --detach
```

The `migrate` container changes the database before the API and the workers start. Make a backup
first.

## Stopping

`docker compose stop` gives every worker 30 seconds for its current step. A longer step continues
from its beginning after the next start. `docker compose down --volumes` deletes everything.
