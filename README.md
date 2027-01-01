# Anycubic Print Manager

[![Release](https://img.shields.io/github/v/release/mancioshell/ha-anycubic-print-manager?include_prereleases&label=beta)](https://github.com/mancioshell/ha-anycubic-print-manager/releases) [![Checks](https://github.com/mancioshell/ha-anycubic-print-manager/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/mancioshell/ha-anycubic-print-manager/actions/workflows/checks.yml) [![GPL-3.0](https://img.shields.io/github/license/mancioshell/ha-anycubic-print-manager)](https://github.com/mancioshell/ha-anycubic-print-manager/blob/main/LICENSE) [![Card asset downloads](https://img.shields.io/github/downloads/mancioshell/anycubic-print-manager-card/total?label=card%20downloads)](https://github.com/mancioshell/anycubic-print-manager-card/releases)

Keep G-code in Home Assistant and schedule a Kobra S1 print. Prepare a dedicated plug and ACE dryer if available. Each printer has its own library and supervised queue.

**[Try the interactive demo](https://mancioshell.github.io/anycubic-print-manager-card/?lang=en)** · [Dashboard card](https://github.com/mancioshell/anycubic-print-manager-card) · [Roadmap](ROADMAP.md) · [Discussions](https://github.com/mancioshell/ha-anycubic-print-manager/discussions) · [Italiano](README.it.md)

<!-- ha-marketplace:exclude-start -->

[![Open the integration in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=mancioshell&repository=ha-anycubic-print-manager&category=integration)

Custom repository · Enable pre-releases. Install Anycubic Cloud first, then Print Manager and finally the optional card.

<!-- ha-marketplace:exclude-end -->

## Try it without a printer

Open the [simulator](https://mancioshell.github.io/anycubic-print-manager-card/?lang=en), choose **Review print** and confirm the sample booking. Use the simulation controls to step through preparation, printing and completion. You can also hold a second file in the queue. The simulator runs in memory using fictional data. Selected files stay in your browser and live video is disabled.

<details>
<summary>Watch a simulated print from booking to history (GIF)</summary>

![Review, booking, preparation, progress and completed job](https://raw.githubusercontent.com/mancioshell/anycubic-print-manager-card/main/docs/walkthrough.gif)

</details>

## Compatibility and test coverage

| Component | Beta support |
| --- | --- |
| Home Assistant | 2026.12+ with an administrator account. Installation and read-only previews verified on Container 2026.12.3. |
| Print Manager | Integration **0.2.0-beta.1** with card **0.2.0-beta.2**. |
| [Anycubic Cloud by ljschmitt](https://github.com/ljschmitt/hass-anycubic_cloud_v3) | Required. Print submission is enabled only on **0.5.7-beta.2** and **0.5.7-beta.5**. |
| Kobra S1 | Firmware 2.7.3.7 on the reference setup. A complete supervised print with this manager is still pending. |
| Filament | Single material, external spool or one primary ACE with slots 1–4. Reference setup uses ACE 2 Pro. |
| Camera | Cloud viewer tested with simulated sessions. Live video needs hardware verification. Optional external Home Assistant camera. |

## Requirements

- Install and configure [Anycubic Cloud by ljschmitt](https://github.com/ljschmitt/hass-anycubic_cloud_v3) first. Check that the Kobra S1 is visible and telemetry works. Submission is enabled only with **0.5.7-beta.2** and **0.5.7-beta.5**. The account and MQTT connection stay with the upstream integration.
- Use a single-material plain-text Anycubic Slicer Next `.gcode` up to 100 MiB, with `printer_model`, `nozzle_diameter`, `paint_info` and extrusion moves. Supported profiles are PLA, PLA+, PETG, ABS and ASA. Verify the nozzle and feed path physically. Multiple ACE units and multicolor jobs are outside the scope of this beta.
- An active Home Assistant administrator is required for all actions. The optional card uses this same user session. Background calls without a user are rejected.

## Acknowledgements and camera support

Thanks to [ljschmitt](https://github.com/ljschmitt) and the [Anycubic Cloud contributors](https://github.com/ljschmitt/hass-anycubic_cloud_v3/graphs/contributors) for the [Home Assistant integration](https://github.com/ljschmitt/hass-anycubic_cloud_v3) and [Anycubic Cloud Card](https://github.com/ljschmitt/hass-anycubic_card). Their work provides account access, MQTT, printer and ACE telemetry, device controls, G-code parsing, cloud upload and the live video player. Print Manager adds local storage, scheduling, cost estimates and a supervised queue. Both Print Manager repositories are independent community projects.

The camera button uses the player bundled with Anycubic Cloud. No standalone Cloud Card installation is required. Choose **Anycubic Cloud** to start a session over HTTPS or localhost. The upstream player handles the authenticated session and connects to the video provider. Closing the dialog, hiding the page or switching to the external camera removes the player. No camera credentials are saved by Print Manager. Playback depends on the model, firmware, network and upstream frontend. The player interface can change with upstream releases.

An optional Home Assistant `camera.*` entity can be selected in the integration options or with `external_camera` in the card editor. The card setting takes precedence. Choose **External camera** to open its native dialog. Set `hide_cloud_camera: true` to hide the Cloud choice. No unrelated camera is selected automatically.

## Planning and activity in 0.2.0-beta.1

The dashboard offers **Now**, **Power on at** and **Print from**. Estimated completion is shown in the review.

- **Hold in queue** saves up to 25 plans per printer in preparation-time order. Only one job can be armed. In **Activity**, clear the bed, review a queued plan, adjust past times and confirm. No automatic chaining or replay. The last 100 outcomes include cancellations and interrupted jobs. Reusing settings always requires a new review.
- Set pre-drying minutes for each material in the integration options. Zero disables its automatic duration. Opt in on each job. The shortest matching ACE preset must cover pre-drying, printing and a 60-minute reserve. Humidity is informational.
- Configure price per kg, price per kWh and average watts in the integration or edit them in **Print options**. Zero leaves a value unspecified. The estimate uses slicer grams and average power across pre-drying and printing. The total requires both components. After completion a continuous W sensor can replace estimated energy with a sample-based calculation over the managed cycle, including cooling when monitored. Filament remains an estimate.
- Preparation, detected print activity, completion and errors update a persistent notification and the optional notify entity. Use the `anycubic_print_manager_job` event for further automation.

<!-- ha-marketplace:exclude-start -->

## Install through Marketplace (HACS)

In **Settings → Marketplace**, connect GitHub and add `mancioshell/ha-anycubic-print-manager` as a custom integration repository. Open **Anycubic Print Manager**, enable beta versions if needed, select the tagged beta and download it. Restart Home Assistant if prompted. Add the integration under **Settings → Devices & services** and choose your existing Cloud device.

Use only one installation method. This repository is available as a custom source. An automatic catalog listing is separate.

<!-- ha-marketplace:exclude-end -->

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
| `finish` | Legacy action only. The current card displays the corresponding print start when reviewing an older queued plan. |
| `now` | Begin preparation after explicit confirmation. |
| `power` | Start the dedicated switch and preparation at the selected time. |
| `print` | Begin preparation five minutes plus the drying interval early. Hold printing until the selected time. Connection, heating and upload can delay submission. |

Local times use the Home Assistant time zone. Ambiguous or nonexistent local times are rejected. Only future reservations with time for preparation are accepted. Inspect trusted G-code in the slicer, verify the clear bed, filament and nozzle and arrange ventilation and supervision before confirming. A pending booking is restored after restart, with a start grace period of less than 60 seconds. A restart during an active cycle marks it interrupted. Check the printer, heater and power manually. The manager never replays an in-flight command. A preparation overrun of more than 20 minutes beyond the planned print threshold blocks submission.

Power-off after cooling is opt-in. The manager must have switched the printer on itself. It checks print history, idle status, temperatures, dryer state and switch ownership. Failure or ambiguity can leave power or an existing dryer timer running. Keep an operator present and use the printer controls if intervention is needed.

## Storage and privacy

The local archive is under `<config>/anycubic_print_manager/<entry_id>/`, outside the public web directory. Include this directory in backups. Removing the integration does not erase it. A new entry uses a different directory. Each booking contains the requesting user ID for revalidation. File names and job information are visible to users who can read the sensor. Only upload files you are authorized to send to Anycubic. The Cloud receives a temporary file immediately before submission. A failed operation may leave a temporary remote copy.

## Development

See [architecture and action contract](docs/architecture.md) and [verification guide](docs/verification.md). The [Home Assistant manifest documentation](https://contributors.home-assistant.io/core/integrations/manifest/#dependencies) describes dependency setup. This project has no separate broker, credentials or background daemon.

Released under [GPL-3.0-only](LICENSE). Anycubic and Home Assistant are trademarks of their respective owners. This project is independent of the manufacturers and upstream maintainers.

## Get help and contribute

Use [Discussions](https://github.com/mancioshell/ha-anycubic-print-manager/discussions) for setup help and the [issue forms](https://github.com/mancioshell/ha-anycubic-print-manager/issues/new/choose) for bugs or feature requests. Read [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) before sharing examples. Keep G-code, tokens, device IDs and raw diagnostics private.
