# Contributing to Anycubic Print Manager

Start a [discussion](https://github.com/mancioshell/ha-anycubic-print-manager/discussions) for setup help or use the [issue forms](https://github.com/mancioshell/ha-anycubic-print-manager/issues/new/choose) for a bug or feature. Check the [roadmap](ROADMAP.md) first. The [card](https://github.com/mancioshell/anycubic-print-manager-card) handles the dashboard and simulator.

## Try a change

Use a virtual environment on Linux with Python 3.14 and run

```sh
python -m pip install -r requirements-test.txt
ruff check .
ruff format --check .
python -m unittest discover -s tests -v
```

See the [action contract](docs/architecture.md) and [verification guide](docs/verification.md). Test with mocks and generated fixtures. Never power a printer, start a dryer or send a real print as part of CI. Keep journal migration, queued confirmations and uncertain submissions covered.

## Send a pull request

Describe the problem, your change, what you tested and what remains unverified. Distinguish simulator, mocked and supervised hardware results. Add regression tests, preserve English and Italian text and link related issues. Mention any dependency on a specific version of the companion project.

Review the patch before submitting. Use synthetic examples only. Keep print files, tokens, local addresses, device identifiers, camera footage and raw diagnostics private. Follow [SECURITY.md](SECURITY.md) for sensitive reports.
