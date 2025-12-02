# QA Checklist — 0.2.8.10

## UI
- [ ] Home page shows unified header with run_id and timestamp
- [ ] Sidebar contains: Period, GEO, Source, Campaign, Creative, Mode switch, Upload Data
- [ ] Forecast v1 renders or shows placeholder
- [ ] Data preview visible after upload

## Logs
- [ ] Launcher log `logs/run_<run_id>.log` exists
- [ ] pip install log present for the same run_id
- [ ] TIMED lines appear for ETL steps when run

## Snapshot
- [ ] `last_snapshot.json` written atomically (no partial files)
- [ ] Contains `run_id` and `timestamp`

## Patch Notes
- [ ] APP_PATCH_NOTES.txt updated with 0.2.8.10 section
