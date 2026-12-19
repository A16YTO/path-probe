# path_probe

A small, modular Python CLI utility that probes candidate URL paths from a wordlist against a target base URL and summarizes HTTP status codes.

## Features

- Builds and deduplicates target URLs from a wordlist file
- Validates CLI arguments and request timeouts before running
- Filters output to show only matching hits with `--only-hits`
- Structured error handling for unreachable hosts, timeouts, and invalid inputs

## Project Structure

- `path_probe.py` — Main CLI entry point (`argparse` setup, execution loop, and summary output)
- `build_urls.py` — Parses and deduplicates wordlist entries into full target URLs
- `probe_url.py` — Sends HTTP requests and handles responses/errors
- `paths.txt` — Sample wordlist for quick local testing

## Requirements

- Python 3.x

## Usage

Run against a local test server using the default wordlist:

```bash
python3 path_probe.py --url [http://127.0.0.1:8000/](http://127.0.0.1:8000/)

