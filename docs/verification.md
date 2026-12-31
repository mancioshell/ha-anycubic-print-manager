# Verification

On Linux with Python 3.14, install `requirements-test.txt` in a fresh virtual environment. Run `python -m unittest discover -s tests -v` and `ruff check .`. Tests use generated files, mocked devices and the Home Assistant service registry.

The local beta review used Home Assistant 2026.12.3 libraries, the upstream 0.5.7-beta.2 and 0.5.7-beta.5 parsers and request classes, and two single-material examples outside this repository. Upload and submission were simulated. Full Home Assistant startup, Marketplace checks and hardware operation remain to be verified.

Before a release, in an isolated Home Assistant environment

- Add two printers and check archive isolation, registry renames, duplicate switch rejection, missing accounts and unsupported versions.
- Import the same file twice, verify duration and footprint and compare against Slicer Next.
- Book a future test in the isolated simulator, restart, verify the reservation, then cancel before the selected time. An interrupted submission must never trigger another order.
- Simulate late metadata, unavailable MQTT, disabled buttons, empty or changed slots, altered presets, manual switching, busy heater targets, no acknowledgement and incomplete telemetry.
- Test the real printer only under supervision and explicit authorization. Check the five option values on the device. Verify actual ACE duration units and job completion signals before enabling optional shutdown.
