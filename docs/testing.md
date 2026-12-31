# Tests and measurements

All numbers on this page were measured. The date and the machine are always given. Repeat them with
the commands before you rely on them.

## What is tested, and how

| Level | What | How to start |
| --- | --- | --- |
| Rules of the engine | Random graphs in random orders ([Hypothesis](https://hypothesis.readthedocs.io)): every run ends, the order does not change the result, a skipped step never runs. Thousands of random workflows: nothing that a document or a model says decides about a webhook without an approval | `uv run pytest tests/domain` |
| Engine with PostgreSQL | Real parallel transactions, lost workers, late results | `uv run pytest tests/integration` |
| Crashes | Real worker processes that are killed | `uv run pytest tests/integration/test_crashes.py` |
| Late effects | A replaced, cancelled or frozen worker, and one without a database, does not start a request | `uv run pytest tests/integration/test_late_effects.py` |
| Repeated cases | The same invoice again, also approved by two people at the same moment | `uv run pytest tests/api/test_repeats.py` |
| API | Every route with every role, errors, sessions, uploads | `uv run pytest tests/api` |
| Security | Addresses, certificates, redirects, signatures, files | `uv run pytest tests/security` |
| Interface | Editor functions, forms, accessibility rules | `npm test` |
| Complete application | Real containers and real browsers: from the PDF to the received webhook | `npm run e2e` |
| Restart | All containers are killed, also the database | `deploy/check-restart.sh` |
| Backup | Everything is deleted and restored | `deploy/check-backup.sh` |
| Real model | The complete application with Ollama instead of stored answers | `deploy/check-real-model.sh`, on demand |
| PDF reader on macOS and Windows | The same tests as on Linux, as far as the system can do it | [`platforms.yml`](../.github/workflows/platforms.yml), on demand |

There is no replacement for the database in any test. Locks and constraints are part of the logic, so
they have to be real.

CI does all of this for every pull request, except for the two that run on demand. It also looks for secrets in all commits and for known
vulnerabilities in the dependencies.

## Results

From the CI run of 31 December 2026 on Ubuntu, for version 1.0.1, with Python 3.12 and
PostgreSQL 18:

| Tests | Result |
| --- | --- |
| Backend | 472 passed, none skipped. Coverage with branches: 91 % |
| Interface | 98 passed |
| Browsers, with three workers | Chromium and Firefox: 85 passed. WebKit: 27 passed. Both numbers contain 3 sign-ins |
| Restart | 2 requests for the interrupted webhook, 1 message, nothing lost |
| Backup | Everything back after deleting all data |

The start commands, the choice of the model and the PDF parser show 0 % in the coverage report, because
they run in other processes. The browser tests and the crash tests execute them.

For the interface no coverage is measured. The number of browser tests counts each page five times,
because the same checks run in light, dark and phone view, in Firefox and in WebKit.

The Turkish interface came after this CI run. With it, on 31 December 2026 on a Mac (Apple M4) with
Chrome 159 and without containers: 110 interface tests and 92 browser tests passed, 3 of them sign-ins.
The Turkish pages are 32 of the 92. Firefox and WebKit were not part of this run.

WebKit runs alone and with one test at a time. Beside the other browsers on the small machine of CI,
two of its tests waited for a button until their time was over, probably because it did not draw any more. Alone, all of its tests passed
five times in a row.

The first tests of the editor used to fail on a busy computer. They waited one second for the page, and this
second contained loading and compiling the editor. Now the part is loaded before the test begins. With 24
busy processes on 16 processors, the former version failed in one of two runs and the new one in none of
three.

The PDF reader without Docker, on machines of GitHub: 21 passed and 3 skipped on macOS, 19 passed and 5
skipped on Windows. What is skipped are limits that these systems do not have.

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
scrolled to the side, or if the console shows an error. The light view is also checked in Firefox and in
WebKit, the engine of Safari. Two more projects check the same pages in Turkish in Chromium: light and wide,
and dark on a phone.

Another browser test starts a run and decides it with the keyboard only, in Chromium and Firefox. In Safari
the Tab key stops at links only with Option or with a setting, and the test browser can do neither. So
**the keyboard was not tested in Safari**.

An automatic check finds only a part of the problems. The application was **not** tested with a screen
reader or by people who need one.

## What was real and what was simulated

| Part | In the tests |
| --- | --- |
| PostgreSQL, transactions, locks | Real, also in the crash tests |
| Killed workers and containers | Real processes, killed with `SIGKILL`. A power failure of the machine was **not** tested |
| Browsers, API, nginx, containers | Real, on Ubuntu in CI. WebKit is the engine of Safari, but not Safari itself |
| PDF files | Real files, but written by a tool of this project. No invoice of a real company |
| Answers of the model | **Stored** in the demo and in all tests that run on every change. The Ollama client is tested against a small imitation of its server |
| Real models | Only in the separate [measurement](models.md#measured-on-the-sample-documents), step by step and not in a complete workflow with the interface |
| Receiver of webhooks | The [small receiver](../backend/src/paperline/receiver.py) of this project. Certificates are tested with a local HTTPS server. **No message was ever sent to a real system on the internet** |
| History on the overview | Real runs, but a tool decided them and moved them to earlier days |
| Backup and restore | Real, with the small amount of data of the demo |
| HTTPS in front of the application | **Not tested**, only described |

## What is not tested

- A real invoice, or a document that this project did not write itself.
- Many people at the same time, and a database with millions of runs.
- Safari itself, and any browser on a real phone.
- Docker on macOS and on Windows.
- A worker that stands still in the few milliseconds between its last question to the database and the
  first byte of a request. The receiver has to handle this.
