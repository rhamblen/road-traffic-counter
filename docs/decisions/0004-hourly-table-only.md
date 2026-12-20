# 0004 — Store the hourly table only

- **Status:** Accepted; narrowed by [0006](0006-per-vehicle-speed-records.md) (one record per vehicle, still no pictures or plates)
- **Date:** 2026-12-18

## Context

The owner asked for one table: per hour, vehicles towards Reading Road, towards
Basingbourne Park, and the total. The camera sees a public road, so pictures would
capture passers-by and number plates.

## Decision

Keep only the hourly counts in SQLite. The live view is held in memory and never saved.
No per-vehicle log, pictures or plates.

## Consequences

- Nothing personal is stored; the database stays tiny.
- Individual counts can't be re-checked afterwards. Checking accuracy means comparing an
  hour against Protect's own recording.
