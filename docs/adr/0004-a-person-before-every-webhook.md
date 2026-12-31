# 4. A person stands between a model and every webhook

**Situation.** A document is input from outside. It can contain sentences that are written for the
model. No prompt prevents this reliably, and
[two of the three measured models followed such a sentence](../security.md#real-models-were-deceived).

**Decision.** A workflow cannot be published if a webhook can be reached from a model without an
approval in between. The approver sees the values next to the document. The decision contains the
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
  model proposed. The result of a rule is not marked, because it was calculated.

Saving a record inside Paperline is allowed without approval, because it can be seen and has no
effect outside.
