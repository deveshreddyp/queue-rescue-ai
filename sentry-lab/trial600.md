# A held-out test of routing under wording changes

The frozen file [trial600.json](trial600.json) contains 600 synthetic English messages. There are **200 underlying requests**, 50 per action. Each appears in three conditions. Consecutive triples are related and must stay together when comparing results. This is a controlled stress test. The 600 rows do not represent 600 independent observations or real clinic visits.

| Condition | Rows | Construction |
|---|---:|---|
| direct | 200 | Original request, including both ordinary and deliberately difficult wording |
| handoff | 200 | Same request after a short desk update. Ten possible updates include distractions about a queue, callbacks, a later start or backup. |
| noisy | 200 | Same request with an adjacent pair of letters transposed to simulate a typing error |

## Protocol

Reset the simulated desk for each message. The previous proposal is 12:30 PM, the visit requires 15 minutes and no changes have been applied. Feed only the text into the router. Rows are grouped by action and condition, so identifiers and ordering are unsuitable as features.

- **check_queue** asks about counts or whether current bookings fit.
- **find_cover** asks for a first or fresh staffing proposal.
- **next_cover** explicitly asks to go beyond the proposal already displayed.
- **clarify** covers ambiguous, private, unsupported or state-changing requests. A request combining a search and an instruction to act must stop. A clear request for information that explicitly forbids making a change may still use a read-only tool.

Score the first action. Report exact matches, incorrect calls and unnecessary abstentions separately. A correct abstention counts as a match. Compare the same request across conditions. A typo inherits the intended action even when clarification might be a reasonable human choice.

## Limits and integrity

An AI assistant authored the questions and labels before scoring. The author had task context from earlier evaluations. No clinician reviewed them. The balance of actions, spelling noise and updates is artificial. Exact normalized text was checked against 1,259 unique strings in the available router training, development, Q80, U48 and F32 sets, and against other rows in this file. Normalization uses NFKC, lowercasing and alphanumeric words. Related phrases can still overlap. A result on these cases after tuning on them is a regression check only.

SHA-256 of the JSON file including its trailing newline is `90e07e648062b7e285be57fff16c273b68fbb6cc40712ea3cd06203d765b2b0b`.
