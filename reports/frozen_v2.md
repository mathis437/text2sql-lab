# Frozen-set report: v2

Prompt `prompts/v2.txt` (sha df29320d087704b3). Pass bar: accuracy >= 80% and Wilson 95% lower bound >= 65%.

| system | correct | n | accuracy | 95% CI |
|---|---|---|---|---|
| v2 | 45 | 45 | 100.0% | 92.1 to 100.0 |
| baseline_trivial (baseline) | 0 | 45 | 0.0% | 0.0 to 7.9 |

Paired exact McNemar vs baseline: v2 only correct 45, baseline only correct 0, p = 5.7e-14.

## By difficulty

| difficulty   |   correct |   n |   accuracy_% |   ci_low_% |   ci_high_% |
|:-------------|----------:|----:|-------------:|-----------:|------------:|
| easy         |        11 |  11 |          100 |       74.1 |         100 |
| medium       |        16 |  16 |          100 |       80.6 |         100 |
| hard         |        18 |  18 |          100 |       82.4 |         100 |

## Verdicts

| verdict   |   n |
|:----------|----:|
| correct   |  45 |

**Verdict: PASSED**
