# Text-to-SQL Lab

[![CI](https://github.com/mathis437/text2sql-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/mathis437/text2sql-lab/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-blue)

How do you know a text-to-SQL prompt works before you let it near a real warehouse?
This repo is a small, fully reproducible answer: a read-only SQL sandbox, a result-based grader, a seeded benchmark, and a protocol that keeps you from fooling yourself. The model scores are the least interesting part, and I say why below.

## TL;DR

| Run | Correct | Accuracy | 95% interval |
|---|---|---|---|
| Trivial baseline (count rows of the first table named), frozen set | 0 / 45 | 0.0% | 0.0 to 7.9 |
| Prompt v1, tuning set | 47 / 50 | 94.0% | 83.8 to 97.9 |
| Prompt v2, tuning set | 50 / 50 | 100.0% | 92.9 to 100.0 |
| **Prompt v2, frozen set, scored once** | **45 / 45** | **100.0%** | **92.1 to 100.0** |

The pass bar (accuracy at least 80% and Wilson lower bound at least 65%) was written into the lock file before the frozen questions were answered. It passed.

**Do not read 45/45 as "the model is good at SQL".** The model that answered also built the benchmark in the same session, the questions come from 18 templates on one small database, and v1 already scored 94%. The result shows the pipeline works and the protocol is enforced. See [Limits](#limits).

![Accuracy by run](docs/fig_accuracy.png)

**[Open the live explorer](https://mathis437.github.io/text2sql-lab/demo.html)**: every question with the generated SQL next to the reference SQL, filterable by difficulty, family and verdict. To run it locally, serve `docs/` with `python -m http.server`.

## What is in here

| Part | What it does |
|---|---|
| `text2sql/sqlexec.py` | Runs model SQL on SQLite read-only: `mode=ro`, `query_only`, an authorizer that allows only SELECT, a 5 s timeout, a 10,000-row cap, one statement only |
| `text2sql/compare.py` | Grades by **execution accuracy**: the predicted result must equal the reference result. Column names and column order are ignored, numbers are rounded to 2 decimals, row order counts only when the question asks for an order |
| `text2sql/benchmark.py` | Seeded generator: 95 questions from 18 families (23 easy, 32 medium, 40 hard), reference SQL, ties and empty results dropped |
| `text2sql/protocol.py` | Tuning and frozen split, the lock, a once-only frozen score with an access log |
| `text2sql/llm_adapter.py` | Blinded export (id and question only), ingest with exact id coverage, and a live API path |
| `tests/` | 40 tests: sandbox safety, grader rules, benchmark determinism, lock and once-only behaviour, committed-lock integrity |

## The protocol

1. **Split.** Questions are split per family into a tuning set (50) and a frozen set (45) with a seeded shuffle.
2. **Tune freely on the tuning set.** Prompt v1 is the schema plus generic rules. It missed 3 of 50.
3. **Read the errors, change the prompt once.** All 3 misses were the same bug: a month number returned as the text `'01'` instead of the integer 1. Prompt v2 adds one rule about that. The other 47 answers did not change.
4. **Freeze.** `python -m text2sql freeze` writes `frozen/lock_v2.json` with the prompt hash, benchmark fingerprint, hash of the grading code and the pass bar. Frozen questions can only be exported after a lock exists.
5. **Score the frozen set once.** `evaluate-frozen` refuses a second run unless you pass `--allow-repeat`, which is logged. It also refuses if the prompt, the benchmark or the grader changed after the lock.

```bash
pip install -r requirements.txt
python -m pytest -q                                  # 40 tests
python -m text2sql score --tag v1 --errors           # tuning: reproduces 47/50
python -m text2sql score --tag v2                    # tuning: reproduces 50/50
python -m text2sql compare --a v2 --b v1             # paired exact McNemar on tuning
python scripts/grader_check.py                       # grader sanity check
python -m text2sql evaluate-frozen --tag v2          # refuses: already scored once
```

The committed lock and access log show a single frozen scoring. `tests/test_committed_lock.py` fails if someone edits the prompt, benchmark or grader afterwards.

## What the one prompt change looked like

![Where prompt v1 failed](docs/fig_v1_errors.png)

v2 fixed 3 questions and broke none (exact McNemar p = 0.25, which is what 3 versus 0 should look like). The tuning comparison is contaminated by construction, because the rule was written after looking at those errors. Only the frozen run counts as evidence.

## Does the grader catch wrong answers?

`scripts/grader_check.py` damages each reference query (drop the WHERE, flip DESC, change a LIMIT, change a number). Of 117 damaged queries that ran, 106 returned a different result and the grader marked all 106 wrong. The other 11 returned the same result as the original (for example a dropped filter that excluded nothing), so accepting them is correct. This checks the grader's wiring, not its judgement on hard cases such as two different but both reasonable readings of a question.

## Limits

- **Author contamination.** I wrote the benchmark generator and the reference SQL, and the same model answered the questions inside this session. An independent number needs a different model, run through the API path (`python -m text2sql llm-run`, needs `ANTHROPIC_API_KEY`). That path is unit-tested with a fake client and has **not** been run on real data. Results here are marked `mode: in_session` and `replayable_by_script: false` in `preds/*.meta.json`.
- **Template benchmark.** Eighteen question templates with different parameters. The frozen set tests new values, not new question types.
- **One family has no frozen question.** Tie filtering left `top_genre_each_year` with a single item, and it landed in tuning. The frozen set covers 17 of 18 families.
- **Small n.** At 45 questions, 100% still leaves a 95% lower bound of 92%.
- **One database, one dialect.** Chinook on SQLite. Nothing here says how a model does on a warehouse with hundreds of tables, ambiguous column names or BigQuery syntax.
- **Execution match is not meaning match.** A wrong query that happens to return the right rows passes. The grader check above only partly covers this.
- **Strict about types.** A month returned as `'01'` counts as wrong against the integer 1. That is a choice about what "correct" means, and it is the entire v1 failure.

## Data and licence

Chinook (Luis Rocha, MIT) is committed as a 1 MB SQLite file, see [DATA_NOTICE.md](DATA_NOTICE.md). Code is MIT, see [LICENSE](LICENSE).
