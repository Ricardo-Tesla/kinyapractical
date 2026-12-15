# KinyaPractical results: pilot-02

24 items: 21 exact (scored automatically) and 3 open (graded by a native speaker against an English rubric, with model names hidden). The two scores are reported separately because they measure different skills; they are not combined into one number.

| Model | Answered | Exact correct | Open (rubric) | Complete |
|---|---|---|---|---|
| gemini-3.5-flash-lite | 24/24 | 21/21 (100%) | 14.5/21 (69%) | yes |
| openrouter-nemotron-ultra | 24/24 | 21/21 (100%) | 13/21 (62%) | yes |
| groq-gpt-oss-120b | 24/24 | 21/21 (100%) | 12.5/21 (60%) | yes |
| groq-qwen3.8-27b | 24/24 | 20/21 (95%) | 10.5/21 (50%) | yes |
| gemini-3.8-flash | 4/24 | 1/21 (5%) | 16/21 (76%) | incomplete |

Sorted by the open-question score, the part that best separates models. 'incomplete' means some answers are missing or not graded yet.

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
