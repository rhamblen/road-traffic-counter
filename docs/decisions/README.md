# Architecture decision records

| # | Decision | Status |
|---|---|---|
| [0001](0001-yolo-on-gpu-not-vision-llm.md) | YOLO on the GPU, not a vision LLM | Accepted |
| [0002](0002-ci-built-images-compose-deploy.md) | Build images in CI; the server holds only compose + .env | Accepted |
| [0003](0003-br0-static-ip.md) | br0 with a static IP and fixed MAC | Accepted |
| [0004](0004-hourly-table-only.md) | Store the hourly table only | Accepted |
| [0005](0005-night-headlights.md) | At night, follow headlights instead of YOLO | Accepted |
| [0006](0006-per-vehicle-speed-records.md) | Keep one record per vehicle, with its speed | Accepted (narrows 0004) |
| [0007](0007-calibration-on-the-web-page.md) | Calibrate from the web page, not .env | Accepted |
| [0008](0008-wheelbase-and-wheel-line.md) | Wheelbase check; measure length and speed on the wheel line | Accepted |
| [0009](0009-night-speeds-from-headlights.md) | Night speeds from headlights, checked at dusk and dawn | Accepted |
| [0010](0010-slowing-linkway-and-parked-cars.md) | Slowing / speeding up, a Linkway guess, and parked cars | Accepted |

Format: Status, Date, Context, Decision, Consequences.
