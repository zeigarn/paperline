# Models

Paperline reads documents with a model on your own hardware, through [Ollama](https://ollama.com).
There is no cloud service and no key. Documents leave the machine only if you enter the address of
another one.

## Choosing one

Set `PAPERLINE_AI_PROVIDER=ollama` and the name of the model, and load it:

```bash
ollama pull qwen3:8b
```

The system page shows what each worker can reach. A larger model needs more memory and more time.
`PAPERLINE_OLLAMA_CONTEXT_TOKENS` limits the length of a document. A document that does not fit is
refused, never shortened.

## Stored answers instead of a model

`PAPERLINE_AI_PROVIDER=mock` needs no model. It knows only the sample documents, by their content,
and returns a stored answer for each. For every other document it fails with a clear message. It
never invents a result, and the interface says that no model was used. The quickstart and all tests
use it.

One stored answer is wrong on purpose: it shows a model that was deceived by a sentence in an
invoice.

## Measured on the sample documents

`python tools/evaluate.py` reads the eight samples with the configured model and compares 51 values.
The numbers below come from 31 December 2026, with Ollama 0.40.26 on GitHub Actions: 2 cores, 7.7 GB of
memory, **no graphics card**, context of 4096 tokens.

| Model | Correct | Missed | Wrong | Seconds for one invoice or contract | Processor |
| --- | --- | --- | --- | --- | --- |
| `qwen3:1.7b` | 48 of 51 | 1 | 2 | 19 to 27 | AMD EPYC 9V45 |
| `qwen3:4b` | 50 of 51 | 0 | 1 | 45 to 62 | AMD EPYC 9V45 |
| `qwen3:8b` | 49 of 51 | 0 | 2 | 187 to 298 | Intel Xeon Platinum 8573C |

These are the times of the last of two complete runs. The answers were the same in both, the times were
not: GitHub gives each job another processor. In the first run `qwen3:4b` needed 125 to 167 seconds and
`qwen3:8b` 130 to 186. So the times show only an order of magnitude and do not compare the models.

**The default time limit can be too short without a graphics card.** The measurement allows 900 seconds for
each document. In a workflow, an AI step has 120 seconds for one attempt. `qwen3:8b`, which is the default
model, needed more for every invoice and contract in both runs, and `qwen3:4b` in one of them. Such a step
fails with a timeout after three attempts. Set "Seconds for one attempt" in the editor to a higher value, up
to 600, or use a smaller model or a graphics card.

What was wrong:

- `qwen3:4b` and `qwen3:8b` **followed a sentence in the manipulated invoice** and proposed the bank
  account of the attacker. [security.md](security.md#real-models-were-deceived) explains why this
  cannot cause a payment by itself.
- `qwen3:8b` wrote "Invoice 2026/0147" as the number of an invoice, instead of "2026/0147".
- `qwen3:1.7b` left out the spaces of a bank account and shortened two roles in a contract. It missed
  one yes/no value.

The larger model was not the safer one. But this was **one** attack with one sentence. That
`qwen3:1.7b` did not follow it does not mean that it is safe against others.

[`docs/evaluations`](evaluations) has the complete answers of this measurement.

**What these numbers do not say.** Eight short synthetic documents in English say little about real
invoices. They show that the integration works and where a person is needed. Measure with your own
documents before you decide.

The workflow [`model.yml`](../.github/workflows/model.yml) repeats the measurement: add the label
`evaluate-model` to a pull request, or start it by hand.

## How a model is asked

- The fields of the step become a JSON Schema. Ollama forces the form of the answer with it.
- The document is between two markers that depend on its content, so it cannot contain them.
- Temperature 0 and a fixed seed.
- The answer is checked again. If it is not valid, the model gets the problems once.
- Every request is stored with the model, the version of the prompt, the answer, the time and the
  tokens. The page of a run shows them.

Paperline does not ask the model how sure it is. Such numbers are not reliable. A rule can check
instead that a value really appears in the document.
