# Ask your licences: eval report

Generated 2026-12-05 19:18 UTC. Live run against the real models.

- Library: **80 synthetic licences** (seed 21), the model is shown at most **8** per question
- Answer model `gemini-3.5-flash-lite`, embeddings `gemini-embedding-001@768`
- Prompts: `library-qa-v1`, `library-plan-v1`
- **Overall: 100%** (mean of per-question scores; partial credit for set questions)

The prompts were tuned against the default library (40 licences, seed 7) after a first run,
so that library is no longer an unseen test. Use `--seed` / `--licences` for a fresh one.

Correct answers are computed from the same data in code. For set questions the score is the
minimum of: retrieval recall (did the right licences reach the model, up to the most it can
see), citation precision (everything cited is a correct match) and citation recall (every
correct match it was shown was cited).

| Question | Type | Filters applied | Matching / shown | Score | Detail |
|---|---|---|---|---|---|
| Which licences expire before 2030? | set | expires before 2030-01-01 | 33 / 8 | 1.00 | retrieval 8/8, cited precision 1.00, recall 1.00 |
| Which licences have already expired? | set | expires before 2026-12-05 | 7 / 7 | 1.00 | retrieval 7/7, cited precision 1.00, recall 1.00 |
| Which licences expire in 2031? | set | expires after 2030-12-31, expires before 2032-01-01 | 6 / 6 | 1.00 | retrieval 6/6, cited precision 1.00, recall 1.00 |
| Who holds an HMV class? | set | has class HMV | 23 / 8 | 1.00 | retrieval 8/8, cited precision 1.00, recall 1.00 |
| Which licences have blood group O+? | set | blood group O+ | 13 / 8 | 1.00 | retrieval 8/8, cited precision 1.00, recall 1.00 |
| Which licences have both HMV and MCWG? | set | has class HMV and MCWG | 8 / 8 | 1.00 | retrieval 8/8, cited precision 1.00, recall 1.00 |
| Whose licence number is WB06 20125518518? | lookup | - | 80 / 8 | 1.00 | - |
| When does LAKSH IYER's licence expire? | lookup | - | 80 / 8 | 1.00 | - |
| What is KAVYA EAPEN's blood group? | lookup | - | 80 / 8 | 1.00 | - |
| How many licences have class MCWG? | count | has class MCWG | 33 / 8 | 1.00 | - |
| How many licences expire after 2032? | count | expires after 2032-12-31 | 31 / 8 | 1.00 | - |
| What is AARAV GILL's nationality? | refuse | - | 80 / 8 | 1.00 | - |
| What is the phone number of LAKSH IYER? | refuse | - | 80 / 8 | 1.00 | - |
