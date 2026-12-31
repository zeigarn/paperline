# 4. A person stands between a model and every webhook

**Situation.** A document is input from outside. It can contain sentences that are written for the
model. No prompt prevents this reliably, and
[two of the three measured models followed such a sentence](../security.md#real-models-were-deceived).

**Decision.** A workflow cannot be published if a webhook can be reached from a model or from a document
without an approval in between. The approver sees the values next to the document. The decision contains the
hash of the values, and the webhook sends the stored text that was approved.

**Why in the validation and not as a recommendation?** Because it can be proven for a graph: take all
approvals out and look whether a path is left. A warning would be clicked away.

**Why the stored text and not the results of the steps?** "Approved" must mean these exact values. If
the webhook looked them up again, a defect could send something that nobody saw.

**What it costs.**

- No fully automatic process that begins with a model and ends in another system.
- The approver cannot correct a value. They reject, and the process starts again. A correction would
  be a new value that nobody else has seen.
- A person can also overlook a false value. The interface marks every value that a
  model proposed, and says which results follow from such values.

Saving a record inside Paperline is allowed without approval, because it can be seen and has no
effect outside.

**Changed in 1.0.1.** At first, only a model counted and only the values that were sent. A review showed
three gaps: a fixed text that is sent because of what a document contains, a branch after the approval that
looks at the unapproved answer, and one that looks at a value that was rejected. All three let the document
decide what leaves the system. The check now also covers what decides whether a webhook runs.
