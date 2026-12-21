import argparse  # Parse CLI flags and generate --help output
from concurrent.futures import ThreadPoolExecutor, as_completed  # Run HTTP probes concurrently across worker threads
import math  # Validate that --timeout is finite (rejects NaN and inf)
from pathlib import Path  # Cross-platform path handling for the default wordlist
import sys  # Write errors to stderr and exit with non-zero status codes

from build_urls import build_urls  # Combine base URL and paths into target URLs
from probe_url import probe_url  # Send a single HTTP request and return status/error info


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
        help="Hide 404 responses and print only matching hit status codes (200, 301, 302, 401, 403).",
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
    args = parser.parse_args()

    # Reject NaN, +/-inf, 0, and negative timeouts before sending any traffic (exit 2)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a positive finite number")

    # Reject zero or negative worker counts so ThreadPoolExecutor never gets an invalid count
    if args.threads < 1:
        parser.error("--threads must be at least 1")

    # Load and deduplicate paths, then build the full list of URLs to probe
    paths = read_paths(args.wordlist)
    urls = build_urls(args.url, paths)

    hits = 0  # Counter for interesting HTTP status codes printed on the main thread
    status_codes = (200, 301, 302, 401, 403)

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
                    print(f"[ERROR]: {url_tested} {err}")
                elif status in status_codes:
                    # Safe to increment without a Lock because only the main thread updates hits
                    hits += 1
                    print(f"[HIT] {status} > {url_tested}")
                elif status == 404:
                    # Respect --only-hits by hiding missing paths
                    if not args.only_hits:
                        print(f"[404] {url_tested}")
                elif not args.only_hits:
                    # Other HTTP status codes (e.g., 405, 500), hidden when --only-hits is set
                    print(status, url_tested, err)

    # Final scan summary using the original target count
    print(f"Summary: {hits} hits out of {len(urls)} urls")
