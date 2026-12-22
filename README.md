# path-probe

A modular Python CLI tool for HTTP directory and path discovery using a wordlist, with concurrent probing via `ThreadPoolExecutor`.

## Project Structure

- `path_probe.py` — CLI entry point, wordlist reader (comment/blank-line stripping and deduplication), input validation, `ThreadPoolExecutor` + `as_completed` loop, and hit summary.
- `probe_url.py` — Sends a single HTTP request using `urllib.request` and returns a normalized dictionary (`url`, `status`, `error`).
- `build_urls.py` — Joins the base URL and candidate paths without double or missing slashes.

## Options

| Flag | Default | Description |
| --- | --- | --- |
| `--url` | `http://127.0.0.1:8000/` | Base target URL to probe (trailing slash optional) |
| `--wordlist` | `paths.txt` | Path to a text file with one candidate path per line (resolved relative to `path_probe.py`) |
| | `--status` | `200,301,302,401,403` | Comma-separated HTTP status codes to count as hits (valid range: `100`–`599`) |
| `--only-hits` | `false` | Hide non-hit responses and print only status codes matching `--status` (or the defaults) |
| `--timeout` | `5.0` | Request timeout in seconds per URL (must be a positive finite number) |
| `--threads` | `10` | Number of concurrent worker threads (minimum `1`) |

## Usage

    # Default scan against a local server
    python3 path_probe.py

    # Threaded scan showing only matching status codes
    python3 path_probe.py --url http://127.0.0.1:8000/ --threads 5 --timeout 3.0 --only-hits

    # Quick module smoke tests
    python3 probe_url.py
    python3 build_urls.py

        # Scan for custom status codes only (e.g., 200 and 403)
    python3 path_probe.py --url http://127.0.0.1:8000/ --status 200,403 --only-hits

## Notes

- **Output order:** Results stream in completion order (`as_completed`), not necessarily the order listed in `paths.txt`.
- **Thread safety:** `probe_url.py` uses per-call requests with no shared mutable state; `hits` and terminal output are updated only on the main thread.
- **Wordlist parsing:** Strips inline `#` comments, trims whitespace, skips empty lines, and deduplicates while keeping first-seen order.
- **Exit codes:** `1` for missing or unreadable wordlist files; `2` for invalid CLI arguments (`argparse` errors).
- **Authorized use only:** Run only against targets and environments where you have explicit permission.
