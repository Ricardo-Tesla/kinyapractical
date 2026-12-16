# KinyaPractical

An open benchmark that measures how well large language models handle **practical, everyday tasks in Kinyarwanda**: running a small shop, mobile money, budgeting, prices and fees, safety and scams, and daily-life questions.

Existing African-language benchmarks mostly test translation, reading comprehension and school maths. KinyaPractical asks the kind of questions people in Rwanda actually ask, in Kinyarwanda, and checks whether the answers are correct and useful.

> **Status: v0.1.** The dataset is complete (199 questions). A pilot on 24 questions is published below; the full run on v0.1 is next.

## The dataset

| | Public | Hidden | Total |
|---|---|---|---|
| Questions | 149 | 50 | 199 |

- **Two topics:** business and money (104 questions) and daily life (95).
- **Four answer types** (public set): 75 exact numbers, 4 exact texts (times, dates, short facts), 24 multiple choice, and 46 open questions graded with a rubric.
- Every question is written in Kinyarwanda, with an English translation for reviewers (the translation is never sent to models).
- Every exact answer comes with worked reasoning or an official source; facts were checked against Rwandan government and provider pages.
- Calculations include common traps: fees added on top, rounding up, amounts written in words, VAT inside a price.
- **Hidden set:** 50 questions that are never published and are only sent to providers that do not train on inputs. Comparing public and hidden scores shows whether a model has seen the public questions before.

See [DATASHEET.md](DATASHEET.md) for how the data was made, its limits and its licence.

## Pilot results (pilot-02)

24 questions (21 exact, 3 open), 5 free models, graded blind by one native speaker.

| Model | Exact correct | Open (rubric) |
|---|---|---|
| gemini-3.5-flash-lite | 21/21 (100%) | 14.5/21 (69%) |
| openrouter-nemotron-ultra | 21/21 (100%) | 13/21 (62%) |
| groq-gpt-oss-120b | 21/21 (100%) | 12.5/21 (60%) |
| groq-qwen3.8-27b | 20/21 (95%) | 10.5/21 (50%) |

Models got almost every pilot calculation right but scored only 50–69% on the open practical questions, so v0.1 has harder calculations and many more open questions. With only 3 open questions, the gaps between models are not yet meaningful. Full report: [runs/pilot-02/report.md](runs/pilot-02/report.md).

Exact and open scores are always reported separately; they measure different skills and are never combined into one number.

## Reproduce the results (no API keys needed)

With Docker:

```bash
docker compose up
```

Without Docker:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -c requirements.lock -e ".[dev]"
kp reproduce
```

`kp reproduce` validates every question, rebuilds each saved run's `report.md` and `results.csv` from the committed responses and grades, and checks that the automatic scores still match the scoring code. It makes no API calls. The saved responses are the official record, because some providers give slightly different answers even at temperature 0.

## Run models yourself

All providers used here have free tiers.

1. Copy `.env.example` to `.env` and add your API keys (never commit `.env`).
2. Check the keys and model names: `kp models --check` (and `kp models --available` to list current model names).
3. Run:

```bash
kp run --run-id my-run --models groq-gpt-oss-120b,gemini-3.5-flash-lite
```

Models and their limits live in `config/models.yaml`; adding a model needs no code. Every answer is cached in `cache/`, so stopping and running the same command again never repeats a call. When a free daily limit is reached, that model stops; run the same command the next day to continue.

Local models run through [Ollama](https://ollama.com) on your own computer (no key, no limits). From Docker, the container looks for Ollama at `host.docker.internal:11434`; this works with Docker Desktop on Windows and macOS. On Linux, start Ollama with `OLLAMA_HOST=0.0.0.0` so the container can reach it.

The hidden set is only for the maintainer: `kp run --split hidden` refuses any model marked `trains_on_inputs: true`.

## Score and grade

```bash
kp score    --run-id my-run   # exact answers, scored automatically
kp grade    --run-id my-run   # open answers: grade against the rubric, model names hidden; q to stop, rerun to continue
kp regrade  --run-id my-run   # about a week later: grade a random 10% again, blind, to measure consistency
kp report   --run-id my-run   # writes runs/my-run/report.md and results.csv
```

Open answers are graded by a native speaker against an English rubric: one point per criterion, plus one point for answering in Kinyarwanda throughout. `kp regrade` picks a fixed random sample, hides the first grades and saves the second grades separately; the report then adds a grading-consistency table (criteria agreement and Cohen's kappa). A second native speaker can run the same command with `--grader <name>`.

## Add questions

```bash
kp new                                # write one question step by step
kp import my_batch.yaml --check       # check a batch file without saving
kp import my_batch.yaml               # save it (all or nothing)
kp validate                           # check the whole dataset
```

See [data/WRITING_GUIDE.md](data/WRITING_GUIDE.md) for how to write good questions. Raw question files can contain hidden questions, so keep them out of git (`questions.txt` and `drafts/` are ignored).

## Publish the dataset on Hugging Face

```bash
kp export     # writes dist/huggingface/: data/test.jsonl (public questions only) and README.md (the dataset card)
```

`kp export` never reads the hidden set and stops if a hidden question is found in the public file. Upload the folder's contents to a new dataset on huggingface.co (for example with the website's "Add file > Upload files", or `huggingface-cli upload <user>/kinyapractical dist/huggingface . --repo-type dataset`).

## Project layout

```text
data/public/items.jsonl   public questions
data/hidden/              hidden questions (never committed)
config/models.yaml        models, limits, trains_on_inputs
config/prompts/           system prompt sent with every question
src/kp/                   the kp command-line tool
runs/<run-id>/            saved responses, grades, report.md, results.csv
tests/                    automated tests (no test calls a real API)
```

## Licence

Code: MIT. Public dataset: CC BY 4.0 (see [DATASHEET.md](DATASHEET.md)).

## Author

Richard Ngabo, Kigali, Rwanda. GitHub: [Ricardo-Tesla](https://github.com/Ricardo-Tesla).
