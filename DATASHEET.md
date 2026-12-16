# KinyaPractical: datasheet

KinyaPractical is a benchmark of practical, everyday questions in Kinyarwanda for testing large language models. It covers small business and money (shops, mobile money, prices, fees, savings groups, loans, scams) and daily life (household budgets, school fees, transport, water and electricity, dates and times, safety).

## Composition

<!-- stats:start -->
149 public questions in this release.

| Answer type | business_money | daily_life | Total |
|---|---|---|---|
| Exact number | 42 | 33 | 75 |
| Exact text (time, date, short fact) | 0 | 4 | 4 |
| Multiple choice | 13 | 11 | 24 |
| Open, graded with a rubric | 24 | 22 | 46 |
| **Total** | 79 | 70 | 149 |
<!-- stats:end -->

Each question is one JSON object with these fields:

| Field | Meaning |
|---|---|
| `id` | Stable ID: `biz-0001` (business and money) or `life-0001` (daily life) |
| `topic` | `business_money` or `daily_life` |
| `task_type` | `calculation`, `factual`, `explanation` or `advice` |
| `prompt_rw` | The question in Kinyarwanda: this is what models receive |
| `prompt_en` | An English translation for reviewers; never sent to models |
| `answer_type` | `exact_number`, `exact_text`, `choice` or `open` |
| `gold` | The correct answer: a number and unit, accepted spellings, or the correct option letter |
| `rubric` | For open questions: criteria worth points, including one point for answering in Kinyarwanda throughout |
| `grading_notes` | For open questions: what to mark down, and what to credit without requiring it |
| `source` | Worked reasoning for calculations, or the official page for facts |
| `valid_as_of` | Date the facts were last checked |
| `split` | `public` (this release) or `hidden` (kept private) |
| `version` | Dataset version that added or last changed the question |

## How the questions were made

- Questions were written by Richard Ngabo, a native Kinyarwanda speaker in Kigali, Rwanda. Some were drafted with help from an AI assistant (Claude); Richard reviewed every question and answer in Kinyarwanda and edited them before they were included. No question was copied from a website, book, exam or another dataset.
- Questions are written the way people actually ask them: a shop owner, a parent, a student, a MoMo agent.
- Calculations carry their own numbers ("in this question, one unit costs 250 RWF") so the answer depends on reasoning, not on prices that change. Many contain a common trap, such as a fee charged on top, a number that must be rounded up, VAT inside a price, or amounts written in words; the trap is named in `source`.
- Facts (short codes, deadlines, public holidays, the ID-card age) were checked against official Rwandan sources such as gov.rw, the Rwanda National Police, RIB, RRA, NIDA, REG and MTN Rwanda. The page used is given in `source`.

## Quality checks

- Every question passes a schema check (`kp validate`) that rejects missing answers, unknown topics, duplicate IDs and open questions without a rubric.
- For release v0.1, every calculation answer was recomputed independently, and calendar answers (weekdays, day counts, dates) were computed by code.
- Text answers are matched as whole words, so "11 Gicurasi" does not count as "1 Gicurasi".
- Open answers are graded blind (model names hidden). A random 10% is graded a second time to measure consistency, and the agreement is published with each run's report.

## Hidden set and contamination

50 questions, balanced across topics and answer types, are kept private and are never published. They are only sent to providers that do not train on inputs. If a model scores much higher on the public questions than on the hidden ones, it may have seen the public questions during training.

## Intended uses

- Measuring how well language models answer practical Kinyarwanda questions, with exact and open scores reported separately.
- Finding typical failures: wrong arithmetic, misread amounts, switching to English, unsafe financial advice, invented facts.

## Out-of-scope uses

- Training or fine-tuning models on the public questions, then reporting scores on them.
- Financial, legal or medical advice: the reference answers are for evaluation, not for advising real people.
- Treating the facts as permanent: fees, numbers and rules can change after `valid_as_of`.

## Limitations

- Small: 199 questions in v0.1 (149 public, 50 hidden), from one main author, so the questions reflect one person's experience of life in Rwanda, mostly urban.
- Some questions were drafted with AI help. Even after native review, their wording may be closer to model-written text than fully human-written questions, which could favour models similar to the drafting assistant.
- Open answers are graded by one native speaker against an English rubric; the consistency check measures, but does not remove, this risk.
- Standard written Kinyarwanda only; no regional variation, speech or audio.
- Facts are correct as of `valid_as_of` (December 2026) and must be rechecked before each new version.

## Maintenance

The dataset has its own version (0.1, 0.2, ...), and every run records the dataset version it used. Scores are only compared across runs on the same version. Corrections are welcome as GitHub issues.

## Licence

The public questions are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): free to share and adapt with credit. The code is under the MIT licence.

## Citation

```bibtex
@misc{ngabo2026kinyapractical,
  author = {Richard Ngabo},
  title  = {KinyaPractical: a benchmark of practical, everyday Kinyarwanda tasks for large language models},
  year   = {2026},
  url    = {https://github.com/Ricardo-Tesla/kinyapractical}
}
```

## Contact

Richard Ngabo, Kigali, Rwanda. GitHub: [Ricardo-Tesla](https://github.com/Ricardo-Tesla).
