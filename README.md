# Anycubic Print Manager

**0.2.0-beta.1** · Home Assistant 2026.12+ · Kobra S1 · [Guida italiana](README.it.md)

Keep a private G-code library in Home Assistant, choose a start time and prepare your printer with optional power and filament drying. Each printer has its own files, status sensor and one armed reservation plus a persistent queue. The [companion card](https://github.com/mancioshell/anycubic-print-manager-card) provides the dashboard controls and an offline demo.

This independent community beta has been tested offline. A supervised hardware trial is still required. Use only trusted, inspected G-code. A local summary or bed outline cannot validate machine instructions.

## Requirements

- Install and configure [Anycubic Cloud by ljschmitt](https://github.com/ljschmitt/hass-anycubic_cloud_v3) first. Check that the Kobra S1 is visible and telemetry works. Submission is enabled only with **0.5.7-beta.2** and **0.5.7-beta.5**. The account and MQTT connection stay with the upstream integration.
- Use a single-material plain-text Anycubic Slicer Next `.gcode` up to 100 MiB, with `printer_model`, `nozzle_diameter`, `paint_info` and extrusion moves. Supported profiles are PLA, PLA+, PETG, ABS and ASA. Verify the nozzle and feed path physically. Multiple ACE units and multicolor jobs are outside the scope of this beta.
- An active Home Assistant administrator is required for all actions. The optional card uses this same user session. Background calls without a user are rejected.

## Acknowledgements and camera support

Thanks to [ljschmitt](https://github.com/ljschmitt) and the [Anycubic Cloud contributors](https://github.com/ljschmitt/hass-anycubic_cloud_v3/graphs/contributors) for the [Home Assistant integration](https://github.com/ljschmitt/hass-anycubic_cloud_v3) and [Anycubic Cloud Card](https://github.com/ljschmitt/hass-anycubic_card). Their work provides account access, MQTT, printer and ACE telemetry, device controls, G-code parsing, cloud upload and the live video player. Print Manager adds local storage, scheduling, cost estimates and a supervised queue. Both Print Manager repositories are independent community projects.

The camera button uses the player bundled with Anycubic Cloud. No standalone Cloud Card installation is required. Choose **Anycubic Cloud** to start a session over HTTPS or localhost. The upstream player handles the authenticated session and connects to the video provider. Closing the dialog, hiding the page or switching to the external camera removes the player. No camera credentials are saved by Print Manager. Playback depends on the model, firmware, network and upstream frontend. The player interface can change with upstream releases.

An optional Home Assistant `camera.*` entity can be selected in the integration options or with `external_camera` in the card editor. The card setting takes precedence. Choose **External camera** to open its native dialog. Set `hide_cloud_camera: true` to hide the Cloud choice. No unrelated camera is selected automatically.

## Planning and activity in 0.2.0-beta.1

Use both Print Manager packages at this version to enable all features. The dashboard demo uses fictional values and disables live video.

- **Finish by** works backwards from the print estimate, drying and five minutes for connection. Delays remain possible. Review the timeline before confirming.
- **Hold in queue** saves up to 25 plans per printer in preparation-time order. Only one job can be armed. In **Activity**, clear the bed, review a queued plan, adjust past times and confirm. No automatic chaining or replay. The last 100 outcomes include cancellations and interrupted jobs. Reusing settings always requires a new review.
- Set pre-drying minutes for each material in the integration options. Zero disables its automatic duration. Opt in on each job. The shortest matching ACE preset must cover pre-drying, printing and a 60-minute reserve. Humidity is informational.
- Configure price per kg, price per kWh and average watts in the integration or edit them in **Print options**. Zero leaves a value unspecified. The estimate uses slicer grams and average power across pre-drying and printing. The total requires both components. After completion a continuous W sensor can replace estimated energy with a sample-based calculation over the managed cycle, including cooling when monitored. Filament remains an estimate.
- Preparation, detected print activity, completion and errors update a persistent notification and the optional notify entity. Use the `anycubic_print_manager_job` event for further automation.

## Install through Marketplace (HACS)

In **Settings → Marketplace**, connect GitHub and add `mancioshell/ha-anycubic-print-manager` as a custom integration repository. Open **Anycubic Print Manager**, enable beta versions if needed, select the tagged beta and download it. Restart Home Assistant if prompted. Add the integration under **Settings → Devices & services** and choose your existing Cloud device.

Use only one installation method. This repository is available as a custom source. An automatic catalog listing is separate.

## Install from source

1. Copy [custom_components/anycubic_print_manager](custom_components/anycubic_print_manager) to the same folder under your Home Assistant configuration directory. Restart Home Assistant in a test environment.
2. Open **Settings → Devices & services → Add integration → Anycubic Print Manager**. Choose an existing Cloud device. Repeat once per supported printer.
3. Pick auto detection, primary ACE or external spool. Choose primary ACE explicitly if the printer is normally powered off and automatic detection is inconclusive. The live feed path must match at startup.
4. Optionally select a **dedicated** switch, power meter in W, overload binary sensor, auto-off switch, camera and notification entity. Both protection inputs must read off if configured. An entity rename keeps its registry identity. Separate switch aliases pointing to the same outlet cannot be detected.
5. For drying configure a matching preset in Anycubic Cloud. PLA starts at 45 °C, the other profiles at 0 (disabled). Verify the material, spool and dryer specifications before enabling a temperature. The selected preset must cover pre-drying, estimated print duration and a 60-minute reserve. No automatic extension is attempted.
6. Install the card or call `anycubic_print_manager.status` with the manager sensor. Check the returned capabilities and archive before planning a supervised trial. Never run two schedulers for the same printer.

## Scheduling

| Mode | Meaning |
| --- | --- |
| `finish` | Aim to finish at the chosen time using the estimated print duration. |
| `now` | Begin preparation after explicit confirmation. |
| `power` | Start the dedicated switch and preparation at the selected time. |
| `print` | Begin preparation five minutes plus the drying interval early. Hold printing until the selected time. Connection, heating and upload can delay submission. |

Local times use the Home Assistant time zone. Ambiguous or nonexistent local times are rejected. Only future reservations with time for preparation are accepted. A pending booking is restored after restart, with a start grace period of less than 60 seconds. A restart during an active cycle marks it interrupted. Check the printer, heater and power manually. The manager never replays an in-flight command. A preparation overrun of more than 20 minutes beyond the planned print threshold blocks submission.

Power-off after cooling is opt-in. The manager must have switched the printer on itself. It checks print history, idle status, temperatures, dryer state and switch ownership. Failure or ambiguity can leave power or an existing dryer timer running. Keep an operator present and use the printer controls if intervention is needed.

## Storage and privacy

The local archive is under `<config>/anycubic_print_manager/<entry_id>/`, outside the public web directory. Include this directory in backups. Removing the integration does not erase it. A new entry uses a different directory. Each booking contains the requesting user ID for revalidation. File names and job information are visible to users who can read the sensor. Only upload files you are authorized to send to Anycubic. The Cloud receives a temporary file immediately before submission. A failed operation may leave a temporary remote copy.

## Development

See [architecture and action contract](docs/architecture.md) and [verification guide](docs/verification.md). The [Home Assistant manifest documentation](https://contributors.home-assistant.io/core/integrations/manifest/#dependencies) describes dependency setup. This project has no separate broker, credentials or background daemon.

Released under [GPL-3.0-only](LICENSE). Anycubic and Home Assistant are trademarks of their respective owners. This project is independent of the manufacturers and upstream maintainers.
