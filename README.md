# Maintenance Window Scheduler

Plan maintenance windows across IANA time zones. The CLI reports which windows are active, which is next, and where windows overlap for the same service. It never schedules jobs, suppresses alerts, or changes external systems.

Requires Python 3.10+ and a system IANA time-zone database. If a Windows Python installation has no time-zone database, install the optional Python `tzdata` package or use WSL.

```text
python windows.py plan.json --at 2027-01-12T08:30:00Z --service api
```

The patch is active for the API and the next API window begins at 09:00 UTC. Use `--at` for reproducible drills; otherwise the current UTC time is used. Window starts and ends are local ISO date-times without offsets. Use the named zone to convert them. For repeated local times at a fall-back transition, add the corresponding `start_fold` or `end_fold`: 0 selects the first occurrence, 1 the second. A skipped spring-forward time is invalid.

Overlaps use half-open bounds (start included, end excluded); back-to-back windows are allowed. Exit **0** means a valid conflict-free plan, **1** means a same-service overlap, and **2** means an invalid plan or timestamp.

## Exercise

Change the API test window's local start from 13:00 to 12:50 in a copy of the plan. Rerun and verify overlap from 08:50 to 09:00 UTC. Then change that window's service and confirm it is no longer flagged.

```text
python -m unittest discover -v
```
