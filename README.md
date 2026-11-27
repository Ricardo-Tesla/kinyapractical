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

## Project layout

- `data/public/` – public questions (JSONL)
- `data/hidden/` – hidden test set, never committed
- `config/` – models, limits and prompts
- `src/kp/` – the `kp` command-line tool
- `runs/` – saved responses and scores, one folder per run

## Licence

Code: MIT. Dataset licence to be confirmed.
