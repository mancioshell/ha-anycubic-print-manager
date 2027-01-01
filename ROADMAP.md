# Print Manager roadmap

This is a set of priorities for discussion. Version numbers are targets and may change. The [release notes](https://github.com/mancioshell/ha-anycubic-print-manager/releases) describe what is available today. The [card roadmap](https://github.com/mancioshell/anycubic-print-manager-card/blob/main/ROADMAP.md) covers the user interface.

## Current beta

The Kobra S1 beta stores single-material G-code in Home Assistant. It can schedule one job at a time, hold additional plans for review, choose a matching ACE preset and record outcomes. The card adds an optional interface and an interactive [simulator](https://mancioshell.github.io/anycubic-print-manager-card/).

## Priorities

| Target | Work | Evidence needed |
| --- | --- | --- |
| 0.3 | Explain each preflight check, add a redacted job timeline and improve the G-code library. | Show why a start was blocked, including separate upload, acknowledgement and activity states. Exercise late replies and restart recovery. |
| 0.4 | Explore optional Spoolman inventory, ACE slot mapping, price per spool and low-stock warnings. | Missing inventory must leave manual selection usable. Reconcile consumption without counting the same job twice. |
| 0.5 | Add actionable notifications, usage statistics and configurable maintenance reminders. | Revalidate users, reservations and printer readiness before a state change. Reject expired actions. |
| 0.6 | Explore tariff windows, solar surplus and household power limits. | Respect explicit print windows and surface unavailable sensors or missed slots. |
| 1.0 | Stabilize supported versions, document upgrade and rollback, evaluate Marketplace catalog submission. | Gather supervised hardware reports and test against an appropriate stable version of Anycubic Cloud. |
| Later | Add other printer models and a multi-printer overview. | Verify each model, firmware, feed path and optional feature independently. |

## Upstream cooperation

We use [Anycubic Cloud](https://github.com/ljschmitt/hass-anycubic_cloud_v3) for device access. A supported print submission interface and a documented camera viewer contract would reduce dependence on internal details. See [the discussion with the upstream community](https://github.com/ljschmitt/hass-anycubic_cloud_v3/discussions/60). No upstream changes are assumed.

## Help with validation

Post a [discussion](https://github.com/mancioshell/ha-anycubic-print-manager/discussions) with your printer model, firmware, software versions, feed path and the exact behavior you observed. Separate simulator results from physical observations. Leave out personal data, G-code, identifiers and access tokens. The [verification guide](docs/verification.md) describes the coverage we need.
