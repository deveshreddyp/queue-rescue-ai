# Locked first-action test

Freeze all three policies and the prompts before running this test. No retraining. The trial is English-only and synthetic. Every request starts with the same visible 12:30 offer in a fictional 18-visit shift with a two-hour delay. A single read-only first action is scored per policy per message. No hidden retries or extra credit for a persuasive answer. Gold labels stay outside the router.

Compare Guard (v1), Revised (v2) and Context (v3). Earlier development cases Q72 ("rota" in a count question) and F04 ("set of hands") motivated replacing isolated noun vetoes with contextual checks. No writes exist. Count correct decisions including warranted clarifications, incorrect tool invocations and unnecessary clarifications. Show median/p95 total agent time by version, but do not select by latency. Same notebook-free Python environment, classifier, planner and verified rendering. Order randomized with seed 231226. Report all versions and compare each related family of phrasings. Correlated variants do not count as independent users.

Ship the candidate as the default free-text demo only if it improves total matches without increasing wrong calls relative to v2 and passes the old 160-case wrong-call check. Otherwise retain v2 and keep the candidate in the comparison. Do not tune on this test or present it as clinic validation.
