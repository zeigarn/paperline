# 3. A graph is one JSON document in a fixed version

**Situation.** Workflows change while runs are active, and an approval can wait for days.

**Decision.** The whole graph is one `jsonb` value. Publishing copies the draft to a version with a
number. A trigger in the database refuses to change or delete versions. A run keeps the version it
started with.

**Why.** A graph is always read and saved as a whole, and it is valid only as a whole. Tables for
steps and connections would need many joins for that and would make "what did this run execute?" a
difficult question. The steps of a *run* have their own rows, because workers take them one by one.

**What it costs.** The database cannot check the inside of a graph with foreign keys. The code does it
before saving and before publishing. "Which workflows use this destination?" needs a JSON query.
