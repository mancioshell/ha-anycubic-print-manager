# Integration boundary

`Card → Home Assistant actions → Manager → Runner → Cloud adapter → Anycubic Cloud`

The manifest declares `anycubic_ha_integration` and `file_upload` as dependencies. This establishes load order. Install and configure the upstream integration first. Its account entries can load later. The manager retries setup when the selected device is unavailable.

Only [adapter.py](../custom_components/anycubic_print_manager/adapter.py) resolves the upstream coordinator, device, entity keys and Python API. The integration uses a private upstream method, `_send_order_start_print`. This is a version-sensitive dependency. The allowlist blocks submission on unreviewed versions. An upstream change in discovery can also affect setup. Before adding a version test the physical device, source mapping, options, job telemetry and power recovery.

The upload path parses local material information with the upstream parser, checks the primary slot mapping, uploads a temporary file, validates the numeric ID, rechecks printer readiness, journals the sending phase, then invokes the low-level submission method once. This avoids an immediate project-metadata lookup after upload. It also avoids retrying a high-level print request on a missing message ID. A missing reply triggers monitoring. Network and server behavior cannot be guaranteed. Verify the device before another attempt.

The local archive uses SHA-256 file IDs, atomic writes and per-printer directories. The manager checks integrity before powering on and again before upload. A pending reservation freezes its configuration. Changes to the manager options are blocked while active. Set the printer to use a single primary feeder or an external spool. An unavailable remaining percentage requires a manual quantity check, a reported empty spool blocks the job.

The schema 2 journal reads schema 1 bookings. The active reservation, up to 25 queued plans and the last 100 outcomes are replaced atomically together. A downgrade to a schema 1 reader requires restoring a compatible journal. Only the current reservation has a timer. Queued and historical records omit the HA user and internal configuration. They are returned by the admin status action. The sensor carries only the queue count and revision alongside the normal single-job view.

## Actions

Call domain `anycubic_print_manager` with `printer` set to the manager sensor entity ID. Request a response to receive JSON. The status sensor exposes `apm_api: 1`, `printer_name`, `zone`, `caps`, `live` and `job`. The library is requested separately.

| Action | Additional fields | Result |
| --- | --- | --- |
| status | none | Sensor attributes, files, queue and history |
| camera_info | none | Admin-only config_entry and printer_id for the upstream player, no session request |
| preview | schedule fields except confirmed | Read-only plan including timeline, preset and estimated cost |
| archive | upload_id from authenticated multipart POST /api/file_upload, field file | file metadata |
| remove | file_id, 64 hex characters | removed |
| schedule | file_id and confirmed, optional fields below | job |
| cancel | job_id, 32 hex characters | job |

Scheduling accepts `mode`, `at` (local ISO date and time), `minutes` (0 uses the file), `heat_seconds` (0 disables drying), `slot` (1–4, required with ACE, omit with external spool), `power_off` (default false). Each of `auto_leveling`, `ai_detect`, `flow_calibration`, `vibration_compensation` and `camera_timelapse` defaults to true. Printer firmware determines actual support.

With `caps.planning: 2`, `mode: finish` uses the requested time minus estimated print duration as the earliest print time. `dry_by_material` replaces `heat_seconds` with the configured duration. Cost overrides are `price_kg`, `price_kwh` and `average_watts`. A 15-second sampler integrates consecutive valid W readings. Missing, stale or invalid samples and gaps longer than 60 seconds disable that calculation.

`schedule` with `enqueue: true` only saves a plan. Re-submit the reviewed fields with the matching `queued_id` and `confirmed: true` to replace it or, with enqueue false and the printer manager idle, to arm it. A release always gets a new ID. `cancel` accepts pending or queued IDs. The event `anycubic_print_manager_job` carries printer name, job_id, phase and event (preparing, started, completed, error or warning).

Read-only example

```yaml
action: anycubic_print_manager.status
data:
  printer: sensor.example_print_manager
response_variable: print_manager
```
