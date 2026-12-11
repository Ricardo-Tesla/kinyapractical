# KinyaPractical results: pilot-02

24 items (21 exact, 3 open). Exact items are scored automatically; open items are graded by a native speaker against an English rubric, with model names hidden.

| Model | Answered | Exact correct | Open (rubric) | Overall |
|---|---|---|---|---|
| gemini-3.5-flash-lite | 24/24 | 21/21 | 14.5/21 (69%) | 96% |
| openrouter-nemotron-ultra | 24/24 | 21/21 | 13/21 (62%) | 95% |
| groq-gpt-oss-120b | 24/24 | 21/21 | 12.5/21 (60%) | 95% |
| groq-qwen3.8-27b | 24/24 | 20/21 | 10.5/21 (50%) | 90% |
| gemini-3.8-flash | 4/24 | 1/21 | 16/21 (76%) | incomplete |

Overall weights exact and open items by how many of each there are. 'incomplete' means some answers are missing or not graded yet.

## Exact items by topic

| Model | business_money | daily_life |
|---|---|---|
| gemini-3.5-flash-lite | 13/13 | 8/8 |
| gemini-3.8-flash | 1/13 | 0/8 |
| groq-gpt-oss-120b | 13/13 | 8/8 |
| groq-qwen3.8-27b | 12/13 | 8/8 |
| openrouter-nemotron-ultra | 13/13 | 8/8 |

## Wrong exact answers

| Item | Model | What happened |
|---|---|---|
| biz-0011 | groq-qwen3.8-27b | expected 9,500, got -1,950,500 |

## Error tags

| Tag | Count |
|---|---|
| incomplete | 6 |
| wrong_fact | 6 |
| unsafe_advice | 1 |
| language_switch | 1 |
| wrong_number | 1 |
