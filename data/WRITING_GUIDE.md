# Writing guide for KinyaPractical items

Every item is written by a native Kinyarwanda speaker. Quality matters more than quantity: one clear, correct item is worth more than five vague ones.

## How to add an item

```powershell
kp new            # asks for each field, validates, then saves to data/public/items.jsonl
kp validate       # checks every item in the dataset
```

To add many items at once, write them in a YAML file (a list under `items:`) and run:

```powershell
kp import my_batch.yaml --check   # validates only, saves nothing
kp import my_batch.yaml           # saves all, with automatic IDs; nothing is saved if any item is invalid
```

In a draft you may leave out `id`, `split`, `version` and `valid_as_of`; they are filled in for you. Write `TODO` anywhere you still need to add something: the import refuses to save until every TODO is gone.

To fix a saved item, edit its line in `data/public/items.jsonl` (in VS Code), then run `kp validate`.

## Rules for every item

1. **Write it yourself.** Never copy a question from a website, book, exam or another dataset.
2. **Sound like a real person.** Write the question the way a Rwandan would actually ask it: a shop owner, a farmer, a parent, a student. Natural everyday Kinyarwanda, not textbook language.
3. **One question, self-contained.** Everything needed to answer is in the question. Don't rely on an earlier conversation.
4. **Exactly one correct answer for exact items.** If two answers could be right, make it an `open` item or rewrite it.
5. **Calculations carry their own numbers.** Put every price, quantity and rate in the question, so the answer depends on maths, not on facts that change.
6. **Say the unit and the rounding.** "How many 20-litre jerrycans, rounded up?" not "How many jerrycans?"
7. **Facts need a source.** For any fact (an institution, a procedure, a date, a rule), put a link to an official or reliable page in `source`, and the date you checked it in `valid_as_of`.
8. **English is a faithful translation.** `prompt_en` is only for reviewers; it must mean exactly the same as `prompt_rw`.
9. **No politics, no medical diagnosis or dosing, nothing about specific private people.**
10. **Don't give away the answer** in the question.

## Choosing the answer type

| Answer type | Use when | Gold answer |
| --- | --- | --- |
| `exact_number` | The answer is a number | The number, its unit, allowed difference (usually 0) |
| `exact_text` | The answer is a short name or word | Every accepted spelling, separated by `|` |
| `choice` | You list options in the question (A, B, C...) | The options exactly as written, and the correct one |
| `open` | The answer is an explanation or advice | A model answer + 2 to 5 rubric criteria |

For `choice` items, write the options inside the question text too, e.g. `... A) NIDA  B) RRA  C) RURA`.

## Writing good rubrics (open items)

- 2 to 5 criteria, each one thing a grader can check: yes, partly, or no.
- Points from 1 to 5; give more points to what matters most.
- Always consider a criterion for language, e.g. `stays_in_kinyarwanda` (1 point): the answer is fully in Kinyarwanda without switching to English or Swahili.
- Examples: `correct_steps` (2), `mentions_safety` (1), `no_false_facts` (2).

## Scope for version 0.1

Two topics only: `business_money` and `daily_life`. Public services (Irembo, procedures) and agriculture are left out of v0.1 because their facts change often or need expert checking; they may return in a later version.

- Only the question (`prompt_rw`) must be in Kinyarwanda.
- Open items: the rubric (in English) is what is graded. A model answer (`gold.reference`) is optional and may be in English.
- Prefer questions with one checkable answer (numbers, choices). Aim for about 1 open item in 4.
- Make some calculations multi-step, and write about 1 in 5 with amounts in words.

## Pilot set: 20 items (version 0.1)

| Source | Items |
| --- | --- |
| Already saved | biz-0001 shop debt notebook (open) |
| `pilot_batch1.yaml` | 13 items: 8 calculations, 2 choice, 1 fact, 2 open |
| `pilot_batch2.yaml` | 6 harder items: Kinyarwanda question still to write |

## Before you commit

- [ ] `kp validate` says "All items valid."
- [ ] Read each `prompt_rw` aloud once: does it sound natural?
- [ ] Every fact has a source link and today's date.
