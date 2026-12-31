# Tests and measurements

All numbers on this page were measured. The date and the machine are always given. Repeat them with
the commands before you rely on them.

## What is tested, and how

| Level | What | How to start |
| --- | --- | --- |
| Rules of the engine | Random graphs in random orders ([Hypothesis](https://hypothesis.readthedocs.io)): every run ends, the order does not change the result, a skipped step never runs. Thousands of random workflows: no value leaves without an approval | `uv run pytest tests/domain` |
| Engine with PostgreSQL | Real parallel transactions, lost workers, late results | `uv run pytest tests/integration` |
| Crashes | Real worker processes that are killed | `uv run pytest tests/integration/test_crashes.py` |
| API | Every route with every role, errors, sessions, uploads | `uv run pytest tests/api` |
| Security | Addresses, certificates, redirects, signatures, files | `uv run pytest tests/security` |
| Interface | Editor functions, forms, accessibility rules | `npm test` |
| Complete application | Real containers and a real browser: from the PDF to the received webhook | `npm run e2e` |
| Restart | All containers are killed, also the database | `deploy/check-restart.sh` |
| Backup | Everything is deleted and restored | `deploy/check-backup.sh` |

There is no replacement for the database in any test. Locks and constraints are part of the logic, so
they have to be real.

CI does all of this for every pull request. It also looks for secrets in all commits and for known
vulnerabilities in the dependencies.

## Results

From the CI run of 31 December 2026 on Ubuntu, with Python 3.12, PostgreSQL 18 and Chromium:

| Tests | Result |
| --- | --- |
| Backend | 405 passed. Coverage with branches: 92 % |
| Interface | 66 passed |
| Browser, with three workers | 59 passed |
| Restart | 2 requests for the interrupted webhook, 1 message, nothing lost |
| Backup | Everything back after deleting all data |

The start commands, the choice of the model and the PDF parser show 0 % in the coverage report, because
they run in other processes. The browser tests and the crash tests execute them.

On Windows one backend test is skipped, because there are no resource limits for processes.

## Throughput

How many steps per second can the queue handle? `python tools/measure_throughput.py` executes
workflows whose steps do almost nothing, so this is the cost of taking, storing and planning.

| Workers | Steps per second, first run | Second run |
| --- | --- | --- |
| 1 | 124 | 109 |
| 2 | 217 | 217 |
| 4 | 384 | 396 |
| 8 | 703 | 703 |

31 December 2026, AMD Ryzen 7 9800X3D with 16 logical processors, 31 GB of memory, Windows 11,
PostgreSQL 18.7 on the same machine.

This is not the speed of real workflows. A step with a model takes seconds or minutes, and then the
model is the limit.

## Accessibility

The browser tests open every important page as light, as dark and as phone view and check it with
[axe](https://github.com/dequelabs/axe-core) for WCAG 2.2 A and AA. They also fail if a page can be
scrolled to the side, or if the console shows an error.

Another browser test starts a run and decides it with the keyboard only.

An automatic check finds only a part of the problems. The application was **not** tested with a screen
reader or by people who need one.

## What is not tested

- A real invoice, or a document in another language than English.
- Many people at the same time, and a database with millions of runs.
- Other browsers than Chromium.
