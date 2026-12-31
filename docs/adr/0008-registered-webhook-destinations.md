# 8. Webhooks go only to registered destinations

**Situation.** An address in the settings of a step could point into the internal network (SSRF), and
an operator could send approved values anywhere.

**Decision.** An administrator registers a destination. Steps choose one from the list. The address
of a destination can never be changed, only switched off. The key for the signature is not in the
database, only the name of an environment variable with the prefix `WEBHOOK_SECRET_`.

Every request resolves the name once, refuses it if one of the addresses is not public, connects to
the checked address and follows no redirect.

**Why can an address not be changed?** A published version says "send to accounting". If the address
behind it could change, a workflow that was checked would send to somewhere else.

**Why the prefix?** Without it, somebody could enter `PAPERLINE_DATABASE_URL` as a signing key and
learn something about it from the signatures.

**What it costs.** A new address needs an administrator and a new version of the workflow. A new key
needs a restart. Receivers with a private address need an exact exception in the environment.
