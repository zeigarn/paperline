# 7. Local models and stored answers behind one interface

**Situation.** Invoices should not leave the building, and there should be no paid service. Tests and
the quickstart have to work on a machine without a graphics card.

**Decision.** A small interface with one method that returns an answer for a schema, and one that
reports the state. Two implementations: Ollama, and stored answers for the sample documents.

**The rule for stored answers:** they are found by the hash of the input. For an unknown document the
provider fails. It never makes something up, and the interface always shows that no model was used.
A mock that returns something plausible would hide that nothing was read.

**What it costs.** The stored answers say nothing about the quality of a model. For that there is a
[measurement with real models](../models.md).

A cloud provider would be one more class. It is left out on purpose, together with the questions
about keys, costs and privacy.
