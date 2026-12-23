# Locked evaluation plan · QueueRescue

Baseline code 168e9a01fffc80e616fff455b2b2a0cb9f1c12b7. No training on this set.
The accompanying requests.txt contains 12 fresh AI-written messages per intent, grouped by gold label before scoring. Exclude normalized exact duplicates of training, development and Q01–80. Reuse the 12:30 offer and 15-minute duration. Measure first-turn action including correct clarification, erroneous calls, and unnecessary clarification for Guard and a MiniLM comparator. No human participants or external grading. Any later revisions are regression checks only.

## Real appointment volumes
Use NHS England Appointments in General Practice March 2026 daily archive (SHA256 d9cd62733b77dc40ff7e02390778c73a9051cff377de7df391eb0d9b9a3d69ad). Estimate same-day booked face-to-face GP appointments (all attendance statuses) per sub-ICB location on March weekdays. Compare previous calendar day, previous weekday, and median of previous four matching weekdays, using only prior dates. Include locations with all March weekdays and required history present. Report mean absolute error and wins/ties/losses against previous weekday. Missing observations are not zeros. No patient schedules or inferred no-shows. The exercise measures recorded bookings, not unmet demand or clinical impact.

## Second lock after U01–48
Both systems chose find_cover on U18 (a later time) and U45 (a write). Revised adds a write veto, explicit time qualifiers and a small set of synonyms. U01–48 is now regression only. Evaluate the frozen Revised and original Guard on the 32 new follow-up cases below in follow32.txt. Same procedure and prior offer. Four classes, eight examples each. No independent authors or clinic users. Only these first-turn responses count.

The first NHS cohort included just 10 of 106 locations due to absent Sunday rows. Also report a secondary analysis dropping the calendar-day comparator and requiring only weekday history. Same March target and no zero imputation.

## Results and reproduction

[Interactive replay](https://queue-rescue-ai.vercel.app/sentry/field.html) · [First lock](https://github.com/deveshreddyp/queue-rescue-ai/commit/a82b0e8789f12ff28be61dcd2113e8e8cadb44bd) · [Second lock](https://github.com/deveshreddyp/queue-rescue-ai/commit/8abb2877401315d69060acc7d3c7f4409ac81928)

Using the comparison requirements and MiniLM files as in README, from this folder run

```sh
python unseen.py /path/to/models local-fresh.json.gz
python final_check.py local-final.json.gz
curl -fL https://files.digital.nhs.uk/BF/BE560D/Appointments_GP_Daily_CSV_Mar_26.zip -o daily.zip
LC_TIME=C python bookings.py daily.zip
python replay_field.py bookings.json
python export_guard.py
```

The browser fixture uses the committed offline SDK recordings in results/fresh.json.gz and results/final-check.json.gz. Trace IDs and times vary per run. The input length veto remains enforced on web inputs. No real records go to Sentry.

| Set | Policy | Correct | Wrong calls | Deferred valid |
|---|---|---:|---:|---:|
| U48 first test | Guard | 42 | 2 | 4 |
| U48 first test | MiniLM | 41 | 2 | 5 |
| U48 replay | Revised | 47 | 0 | 1 |
| F32 new | Guard | 28 | 0 | 4 |
| F32 new | Revised | 29 | 0 | 3 |
| Q80 replay | Guard | 73 | 0 | 7 |
| Q80 replay | Revised | 72 | 0 | 8 |

U18 and U45 failed on both original policies. F02 was the one improvement on F32. F04, F14 and F21 were deferred. Q72 regressed because the word “rota” also appears in a legitimate question. The policy is conservative and fallible. No tool can edit a schedule.

[NHS England March 2026](https://digital.nhs.uk/data-and-information/publications/statistical/appointments-in-general-practice/march-2026) · Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

The primary comparison included 220 area-days (10 locations), 990,084 bookings. Previous calendar day, previous weekday and median of four matching weekdays had MAE 1663.43, 743.48 and 122.62. The median beat the previous weekday on 187 days and lost on 33. In the broader secondary check, 4,318,398 bookings across 2,332 area-days (106 locations) gave MAE 345.02 vs 75.93, with 1,926 wins for the median. All observations are from the same March release. Historical counts may be revised. This is a retrospective planning baseline separate from the simulated slot planner. It cannot estimate unmet demand or prove clinical outcomes.
