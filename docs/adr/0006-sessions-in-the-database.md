# 6. Sessions in the database instead of JWT

**Situation.** The browser has to prove who is signed in.

**Decision.** A random token in a cookie that scripts cannot read. The database stores only its
SHA-256. Changing requests also need an allowed `Origin`.

**Why.** Sessions must end at once when somebody is switched off or changes the password. A JWT is
valid until it expires, and a list of revoked ones would be a session table again. There is one
backend and one database, so the advantage of a JWT, checking it without a database, is worth
nothing here. A token in the storage of the browser could be read by any script.

A fast hash is enough for the token, because it has 256 random bits. Passwords use Argon2.

**What it costs.** One more query for each request.

**When something else is better.** Several services with their own databases, or the accounts of a
company: OpenID Connect.
