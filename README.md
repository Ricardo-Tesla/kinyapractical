# KinyaPractical

A benchmark that measures how well large language models handle **practical, everyday Kinyarwanda tasks**: small business and mobile money, agriculture, public services, and daily life.

> Status: early development (v0.1). Results are not published yet.

## Why

Existing African-language benchmarks test translation, reading comprehension and school maths. KinyaPractical tests whether models give correct, useful answers to the questions Rwandans actually ask.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
kp version
pytest -q
```

## Running models

1. Copy `.env.example` to `.env` and add your free API keys (never commit `.env`).
2. Check them: `kp models --check`
3. Run a pilot: `kp run --run-id pilot-01 --models groq-llama-70b,ollama-gemma3-12b --limit 20`

Answers are cached in `cache/`, so stopping and rerunning with the same `--run-id` never repeats a call.
When a free daily limit is reached the model stops; run the same command again the next day to continue.
Results are saved in `runs/<run-id>/responses.jsonl`.

## Scoring

```bash
kp score  --run-id pilot-02   # exact answers, automatic
kp grade  --run-id pilot-02   # open answers: you grade against the rubric, model names hidden; q to stop, rerun to continue
kp report --run-id pilot-02   # writes runs/pilot-02/report.md
```

## Project layout

- `data/public/` – public questions (JSONL)
- `data/hidden/` – hidden test set, never committed
- `config/` – models, limits and prompts
- `src/kp/` – the `kp` command-line tool
- `runs/` – saved responses and scores, one folder per run

## Licence

Code: MIT. Dataset licence to be confirmed.
