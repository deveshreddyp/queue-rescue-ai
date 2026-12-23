# Will the safer desk generalize?

The original 600 messages and earlier experiments are now development data. V4 learns from their direct requests, recovers unambiguous swapped letters and checks for writes before any tool call. The read-only planner and rendering checks are unchanged. V4 was developed without reading the R-series questions. No client or staff records are involved.

## Evaluation fixed before inspecting predictions

1. A separate AI author supplies 160 new synthetic requests and a separate background note per request. A second AI reader sees only request text and assigns a label independently of author labels and model outputs. No human grading. Exclude exact normalized request matches to previous data and within-set duplicates from the primary comparison and disclose them. Never drop disagreements. Score against the first labels, also against the second interpretation.
2. Use the same previous 12:30 proposal and a 15-minute requirement. Both v2 and v4 receive only the explicit request. A third control, v2 with the note included, tests context contamination separately. Run in shuffled order, seed 4412. Compare first actions, including correct refusals. A tool call is wrong if its name differs from the reference, including when no call was warranted. All other errors are unnecessary deferrals. Check the SDK's actual tool spans, not just reported labels. No retries to improve scores.
3. Promote v4 in the new desk only if its primary accuracy strictly improves, its wrong-call count does not rise, and on the second labels its correct count is at least as high with no increase in wrong calls. Otherwise retain v2. Retain every original benchmark and report by cohort. No changes to the deployed scheduling app.
