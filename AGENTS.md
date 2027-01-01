# Working on Anycubic Print Manager

These instructions cover the Home Assistant integration in this repository. The [dashboard card](https://github.com/mancioshell/anycubic-print-manager-card) has its own build, tests and release cycle. Start with [the action contract](docs/architecture.md) and [verification guide](docs/verification.md).

## Development

- Use Python 3.14 and an isolated environment. The reference CI runs on Linux. From the repository root run `python -m pip install -r requirements-test.txt`, `ruff check .`, `ruff format --check .` and `python -m unittest discover -s tests -v`. CI also runs hassfest and Marketplace validation in the integration category.
- Source lives under `custom_components/anycubic_print_manager/`. Keep timing, material and cost rules in `planner.py`, parsing in `gcode.py`, file and journal writes in `storage.py`, scheduling in `manager.py` and hardware sequencing in `runner.py`.
- Confine upstream imports and private Anycubic Cloud calls to `adapter.py`. Use the configured upstream account. Do not collect credentials, vendor the Cloud component or create a second MQTT client. Retain attribution. Verify each supported version before changing the allowlist.
- Preserve the sensor contract (`apm_api: 1`) and gate additions on capabilities. Keep schemas, `services.yaml`, `strings.json`, English and Italian translations, examples and tests aligned. Review changes against the companion card. A change here must not require silently updating an existing dashboard.
- Use synthetic fixtures. Cover missing telemetry, time zones, scheduling windows, invalid input, interrupted jobs and delayed or ambiguous responses when relevant. Add a regression test for bug fixes.

## Physical operations and data

- Keep normal development and CI offline from real printers, cameras, smart switches and dryers. Mock all hardware, service calls and network boundaries. Use a supervised hardware trial only when explicitly requested. Do not schedule a real job to demonstrate an interface.
- Maintain admin validation, a fresh human confirmation before each release from the queue, at most one armed job per printer and no unattended chaining. A preview must not save a booking or issue a command.
- Preserve file integrity checks and per-printer isolation. Read older journals, write atomically and test recovery across restarts. Never replay a submission after an interruption or ambiguous acknowledgement. Monitor the printer instead.
- Keep the startup, slot, material, nozzle, power ownership, dryer and cooling checks. Cancelling a reservation is not an emergency stop.
- Keep G-code, personal paths, camera images, credentials, device IDs and raw diagnostics out of git, logs and public examples. Follow [SECURITY.md](SECURITY.md).

## Delivery

Document behavior changes and migration implications in both READMEs. Keep public roadmap items separate from available features. Release only when requested. Match the Git tag (without its leading `v`) to the manifest version and verify the actual Marketplace package. Respect the contributor's configured Git identity. Treat publishing a release, installing it on a live instance and restarting Home Assistant as distinct operations.
