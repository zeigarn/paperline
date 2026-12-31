# Paperline backend

The API and the worker are one Python package with two start commands. See the
[main README](../README.md) for the setup and [docs/architecture.md](../docs/architecture.md) for the
structure.

```sh
uv sync
uv run alembic upgrade head
uv run paperline serve    # API
uv run paperline worker   # execution engine
uv run pytest -n 4
```
