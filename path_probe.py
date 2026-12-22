import argparse  # Parse CLI flags and generate --help output
from concurrent.futures import ThreadPoolExecutor, as_completed  # Run HTTP probes concurrently across worker threads
import math  # Validate that --timeout is finite (rejects NaN and inf)
from pathlib import Path  # Cross-platform path handling for the default wordlist
import sys  # Write errors to stderr and exit with non-zero status codes

from build_urls import build_urls  # Combine base URL and paths into target URLs
from probe_url import probe_url  # Send a single HTTP request and return status/error info

DEFAULT_STATUS_CODES = {200, 301, 302, 401, 403}  # Default HTTP status codes treated as hits


def read_paths(path):
    """Read candidate paths from a wordlist, stripping comments and duplicates."""
    paths = []
    seen = set()  # Track already-added paths to preserve order while deduplicating

    try:
        with open(path, encoding="utf-8") as file:
            for line in file:
                # Strip inline comments starting with '#' and trim surrounding whitespace
                cleaned = line.split("#", 1)[0].strip()
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    paths.append(cleaned)
    except FileNotFoundError:
        # Missing wordlist is a fatal input error; report to stderr and exit 1
        print(f"wordlist not found: {path}", file=sys.stderr)
        sys.exit(1)
    except OSError as exc:
        # Catch directories, permission errors, and other OS-level read failures
        print("[ERROR]", path, exc, file=sys.stderr)
        sys.exit(1)

    return paths


def parse_status_codes(raw_value):
    """Parse comma-separated HTTP status codes into a validated set of integers."""
    codes = set()  # Deduplicated set for fast membership checks in the result loop

    for part in raw_value.split(","):
        token = part.strip()  # Ignore spaces around commas (e.g., "200, 403")
        if not token or not token.isdigit():
            # Reject empty segments (e.g., "200,,403") and non-numeric tokens
            raise ValueError(f"invalid status code: {part!r}")

        code = int(token)
        if not 100 <= code <= 599:
            # Enforce standard HTTP status code bounds
            raise ValueError(f"status code out of range (100 - 599): {code}")

        codes.add(code)

    return codes


if __name__ == "__main__":
    # Resolve paths.txt relative to this script so running from another folder still works
    wordlist_path = Path(__file__).resolve().parent / "paths.txt"

    parser = argparse.ArgumentParser(
        description="Sends HTTP requests for candidate paths against a base URL using a wordlist file and summarizes matching status codes"
    )
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8000/",
        help="Base target URL to probe, including http:// or https:// (trailing slash optional). Defaults to http://127.0.0.1:8000/",
    )
    parser.add_argument(
        "--wordlist",
        default=wordlist_path,
        help="Path to a text file containing one candidate path per line. Defaults to paths.txt in the script's directory.",
    )
    parser.add_argument(
        "--only-hits",
        action="store_true",
        help="Hide non-hit responses and print only matching hit status codes.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        help="Request timeout in seconds per URL. Defaults to 5.0.",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=10,
        help="Number of concurrent worker threads. Defaults to 10.",
    )
    parser.add_argument(
        "--status",
        default=None,
        help="Comma-separated HTTP status codes to count as hits (e.g., 200,301,403). Overrides the default hit list.",
    )
    parser.add_argument(
        "--output",
        type = Path,
        default = None,
        help ="optional path to write scan results (matches terminal output)"
    )
    args = parser.parse_args()

    # Use custom --status codes when provided; otherwise fall back to the default hit set
    if args.status is not None:
        try:
            status_codes = parse_status_codes(args.status)
        except ValueError as exc:
            parser.error(f"--status {exc}")
    else:
        status_codes = DEFAULT_STATUS_CODES

    # Reject NaN, +/-inf, 0, and negative timeouts before sending any traffic (exit 2)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a positive finite number")

    # Reject zero or negative worker counts so ThreadPoolExecutor never gets an invalid count
    if args.threads < 1:
        parser.error("--threads must be at least 1")

    # Load and deduplicate paths, then build the full list of URLs to probe
    paths = read_paths(args.wordlist)
    urls = build_urls(args.url, paths)
        # Open output file before probing so invalid/unwritable paths fail fast (exit 1)
    out_file = None
    if args.output is not None:
        try:
            # Create missing parent folders and truncate/overwrite any existing output file
            args.output.parent.mkdir(parents=True, exist_ok=True)
            out_file = args.output.open("w", encoding="utf-8")
        except OSError as exc:
            print(f"[ERROR]: cannot open output file {args.output}: {exc}", file=sys.stderr)
            sys.exit(1)

    hits = 0  # Counter for matching HTTP status codes printed on the main thread

    # Always close out_file on exit, including errors or KeyboardInterrupt
    try:
        # Skip pool creation if there are no target URLs to probe
        if urls:
            # Avoid spawning idle worker threads beyond the number of queued URLs
            max_workers = min(args.threads, len(urls))

            # Automatically shut down and join worker threads when the block exits
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                # Queue every probe immediately; each entry is a Future ticket, not the final response
                futures = [
                    executor.submit(probe_url, url, timeout=args.timeout)
                    for url in urls
                ]

                # Process results in completion order (not necessarily paths.txt order) on the main thread
                for future in as_completed(futures):
                    # Block until this specific Future finishes; re-raises unhandled worker exceptions
                    result = future.result()
                    status = result["status"]
                    url_tested = result["url"]
                    err = result["error"]

                    if status is None:
                        # Transport/network failure (DNS, connection refused, timeout)
                        line = f"[ERROR]: {url_tested} {err}"
                        print(line)
                        if out_file is not None:
                            # Mirror terminal line to file on the main thread (no lock needed)
                            out_file.write(line + "\n")
                    elif status in status_codes:
                        # Safe to increment without a Lock because only the main thread updates hits
                        hits += 1
                        line = f"[HIT] {status} > {url_tested}"
                        print(line)
                        if out_file is not None:
                            out_file.write(line + "\n")
                    elif not args.only_hits:
                        # Non-hit HTTP responses are hidden when --only-hits is enabled
                        if status == 404:
                            line = f"[404] {url_tested}"
                        else:
                            line = f"{status} {url_tested} {err}"
                        print(line)
                        if out_file is not None:
                            out_file.write(line + "\n")

        # Final scan summary using the original target count
        summary = f"Summary: {hits} hits out of {len(urls)} urls"
        print(summary)
        if out_file is not None:
            # Record final summary at the bottom of the output file
            out_file.write(summary + "\n")
    finally:
        if out_file is not None:
            # Flush and release the file descriptor
            out_file.close()

