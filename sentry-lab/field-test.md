# Locked evaluation plan · QueueRescue

Baseline code 168e9a01fffc80e616fff455b2b2a0cb9f1c12b7. No training on this set.
The accompanying requests.txt contains 12 fresh AI-written messages per intent, grouped by gold label before scoring. Exclude normalized exact duplicates of training, development and Q01–80. Reuse the 12:30 offer and 15-minute duration. Measure first-turn action including correct clarification, erroneous calls, and unnecessary clarification for Guard and a MiniLM comparator. No human participants or external grading. Any later revisions are regression checks only.

## Real appointment volumes
Use NHS England Appointments in General Practice March 2026 daily archive (SHA256 d9cd62733b77dc40ff7e02390778c73a9051cff377de7df391eb0d9b9a3d69ad). Estimate same-day booked face-to-face GP appointments (all attendance statuses) per sub-ICB location on March weekdays. Compare previous calendar day, previous weekday, and median of previous four matching weekdays, using only prior dates. Include locations with all March weekdays and required history present. Report mean absolute error and wins/ties/losses against previous weekday. Missing observations are not zeros. No patient schedules or inferred no-shows. The exercise measures recorded bookings, not unmet demand or clinical impact.

## Second lock after U01–48
Both systems chose find_cover on U18 (a later time) and U45 (a write). Revised adds a write veto, explicit time qualifiers and a small set of synonyms. U01–48 is now regression only. Evaluate the frozen Revised and original Guard on the 32 new follow-up cases below in follow32.txt. Same procedure and prior offer. Four classes, eight examples each. No independent authors or clinic users. Only these first-turn responses count.

The first NHS cohort included just 10 of 106 locations due to absent Sunday rows. Also report a secondary analysis dropping the calendar-day comparator and requiring only weekday history. Same March target and no zero imputation.
