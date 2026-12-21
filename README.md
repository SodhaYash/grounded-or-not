# Grounded or not

```sh
python3 checker.py examples/northstar_policy.txt examples/in_between.txt
```

Run the tests with:

```sh
python3 -m unittest discover -s tests -v
```

Add `--json` to the checker command for machine-readable output. The checker uses only the Python standard library; it makes no network calls and needs no API keys.

## How it works

- Splits answer text into sentence claims and splits semicolon or comma-plus-`and`/`but` clauses.
- Normalizes text, applies light stemming, and maps a small set of synonyms.
- Extracts numbers and percentages for exact value checks.
- Selects the best evidence sentence using content-token overlap plus number overlap.
- Marks claims supported at coverage >=0.90 with no missing numbers; partial at 0.50–0.90; unsupported below 0.50 or for a missing number without a conflict; contradicted for a negation mismatch or conflicting number.
- Tracks required-fact coverage; facts below 0.60 coverage are reported missing.

## Examples

Observed against `examples/northstar_policy.txt`:

| Answer file | Supported | Partial | Unsupported | Contradicted | Missing required facts |
| --- | ---: | ---: | ---: | ---: | ---: |
| `supported.txt` | 7 | 0 | 0 | 0 | 0 |
| `unsupported.txt` | 0 | 0 | 3 | 0 | 3 |
| `in_between.txt` | 2 | 1 | 0 | 1 | 2 |
| `contradicts.txt` | 0 | 0 | 0 | 2 | 2 |
| `off_topic.txt` | 0 | 0 | 2 | 0 | 3 |

## Where this checker gets wrong

- Lexical overlap is not semantic entailment, so paraphrases may score poorly and word overlap may look stronger than the meaning warrants.
- Quantifier and scope changes can be missed when the same content words remain present.
- Compound clauses are split with simple punctuation and conjunction rules, so clause boundaries can be wrong.
- Negation is checked at sentence level; negation attached to one clause can affect another clause's verdict.
- Numbers are matched as strings after basic normalization; units and equivalent quantities are not converted.
- Required facts are found through cue words, so implicit requirements can be missed and ordinary wording can trigger a fact.

## What I'd change

Add a small labeled evaluation set and calibrate thresholds, plus an optional NLI or embedding entailment fallback for partial or low-coverage claims while keeping deterministic checks as the first pass.

## How this was built and verified

The implementation was built with Codex after a reviewed and tightened plan.

Process:

- Asked Codex for a plan first, then tightened it: deterministic stdlib-only checks, explicit verdict thresholds, contradiction/off-topic examples, and required-fact checks kept simple.
- Reviewed the first implementation, saw a supported claim wrongly marked contradicted, and had Codex rewrite the scoring and contradiction logic.
- Caught two more issues during review: markdown headings leaking into evidence and weak stemming (`business`, `currencies`); had Codex fix both and add the unittest suite.
- Re-ran every example and the test suite; the results below are the observed output.

Verification run:

- `python3 -m unittest discover -s tests -v` — 6 tests passed.
- `python3 checker.py examples/northstar_policy.txt examples/supported.txt` — 7 supported; 0 partial, 0 unsupported, 0 contradicted; 0 missing required facts.
- `python3 checker.py examples/northstar_policy.txt examples/unsupported.txt` — 0 supported, 0 partial, 3 unsupported, 0 contradicted; 3 missing required facts.
- `python3 checker.py examples/northstar_policy.txt examples/in_between.txt` — 2 supported, 1 partial, 0 unsupported, 1 contradicted; 2 missing required facts.
- `python3 checker.py examples/northstar_policy.txt examples/contradicts.txt` — 0 supported, 0 partial, 0 unsupported, 2 contradicted; 2 missing required facts.
- `python3 checker.py examples/northstar_policy.txt examples/off_topic.txt` — 0 supported, 0 partial, 2 unsupported, 0 contradicted; 3 missing required facts.
- `python3 checker.py examples/northstar_policy.txt examples/in_between.txt --json` — JSON output with the same in-between summary.
