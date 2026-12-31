# Security policy

Paperline is a portfolio project. Nobody independent has audited it. Do not use it for real personal
data or on the open internet without the work that is listed under
[what is missing](docs/security.md#what-is-missing-for-real-use).

## Versions

Only the latest version gets corrections.

## Reporting a problem

Please report it privately with a [security advisory](https://github.com/zeigarn/paperline/security/advisories/new)
and not in a public issue. Say what an attacker can do, how to repeat it, and which version you used.
Please use only the sample documents and never real personal data.

There is no reward and no promised time for an answer.

## What is known

[docs/security.md](docs/security.md) describes the threats, the protection and what remains. The most
important open points are:

- A model can be deceived by text in a document. A person has to notice it, and can overlook it.
- A webhook can arrive twice. The receiver has to recognise the repetition.
- The PDF reader is a separate process with limits, but not a complete sandbox.
- There is no second factor, no encryption of stored documents and no way to delete them.
- Every signed-in person sees all runs and their values.
