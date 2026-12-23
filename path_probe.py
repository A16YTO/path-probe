import argparse  # Parse CLI flags at bumuo ng --help output
from concurrent.futures import ThreadPoolExecutor, as_completed  # Magpatakbo ng HTTP probes nang sabay-sabay sa worker threads
import math  # I-validate na finite ang --timeout (hinaharang ang NaN at inf)
from pathlib import Path  # Cross-platform path handling para sa files at folders
import sys  # Magsulat ng fatal errors sa stderr at mag-exit nang non-zero

from build_urls import build_urls  # Pinagsasama ang base URL at candidate paths
from probe_url import probe_url  # Nagpapadala ng isang HTTP request at nagbabalik ng normalized result dict

DEFAULT_STATUS_CODES = {200, 301, 302, 401, 403}  # Default na HTTP status codes na itinuturing na hit


def read_paths(path):
    """Read candidate paths from a wordlist, stripping comments and duplicates."""
    paths = []  # Mag-iimbak ng final na listahan ng unique paths sa unang pagkakasunod-sunod
    seen = set()  # Mabilis na lookup set para maiwasan ang duplicate entries

    try:
        with open(path, encoding="utf-8") as file:  # Buksan ang wordlist gamit ang UTF-8 encoding
            for line in file:
                # Tanggalin ang inline comments na nagsisimula sa '#' at i-trim ang spaces
                cleaned = line.split("#", 1)[0].strip()
                if cleaned and cleaned not in seen:  # Laktawan ang blank lines at duplicates
                    seen.add(cleaned)
                    paths.append(cleaned)
    except FileNotFoundError:
        # Fatal input error kung wala ang wordlist; i-report sa stderr at exit 1
        print(f"wordlist not found: {path}", file=sys.stderr)
        sys.exit(1)
    except OSError as exc:
        # Saluhin ang directories, permission errors, o iba pang OS read failures
        print("[ERROR]", path, exc, file=sys.stderr)
        sys.exit(1)

    return paths


def parse_status_codes(raw_value):
    """Parse comma-separated HTTP status codes into a validated set of integers."""
    codes = set()  # Deduplicated set para sa mabilis na membership checks sa result loop

    for part in raw_value.split(","):
        token = part.strip()  # Tanggalin ang spaces sa paligid ng comma (hal. "200, 403")
        if not token or not token.isdigit():
            # Harangan ang empty segments (hal. "200,,403") at non-numeric tokens
            raise ValueError(f"invalid status code: {part!r}")

        code = int(token)
        if not 100 <= code <= 599:
            # Siguraduhing pasok sa standard HTTP status code bounds
            raise ValueError(f"status code out of range (100 - 599): {code}")

        codes.add(code)

    return codes


def emit_line(line: str, out_file=None) -> None:
    """Write a line to stdout and optionally mirror it to an open output file."""
    print(line)  # Ipakita ang linya sa live terminal output
    if out_file is not None:  # Gamitin ang `is not None` para malinaw at eksakto ang check
        out_file.write(f"{line}\n")  # Magdagdag ng manual newline dahil hindi naglalagay ang write()


def format_meta(result: dict) -> str:
    """Format optional response metadata (length and redirect target)."""
    parts = []  # Mag-iipon ng non-empty metadata fragments
    length = result.get("length")  # Opsyonal na Content-Length (bytes) mula sa probe_url
    redirect_url = result.get("redirect_url")  # Opsyonal na final URL kung nag-redirect

    if length is not None:  # Ipakita ang byte size kahit 0B ang sagot
        parts.append(f"{length}B")
    if redirect_url:  # Ipakita lang ang redirect arrow kapag may ibang final URL
        parts.append(f"-> {redirect_url}")

    # Balutin sa parentheses kapag may metadata; kung wala, empty string para malinis ang linya
    return f" ({', '.join(parts)})" if parts else ""


if __name__ == "__main__":
    # I-anchor ang default paths.txt sa folder ng script kahit iba ang current working directory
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
        type=Path,
        default=None,
        help="Optional path to write scan results (matches terminal output)",
    )
    args = parser.parse_args()  # I-parse ang lahat ng CLI arguments

    # Gamitin ang custom --status kung ibinigay; kundi, fallback sa DEFAULT_STATUS_CODES
    if args.status is not None:
        try:
            status_codes = parse_status_codes(args.status)
        except ValueError as exc:
            parser.error(f"--status {exc}")  # Exit 2 sa maling status input
    else:
        status_codes = DEFAULT_STATUS_CODES

    # Harangan ang NaN, +/-inf, 0, at negative timeouts bago magpadala ng traffic (exit 2)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a positive finite number")

    # Harangan ang zero o negative threads para hindi mag-error ang ThreadPoolExecutor (exit 2)
    if args.threads < 1:
        parser.error("--threads must be at least 1")

    # Basahin at i-dedupe ang wordlist, tapos buuin ang buong listahan ng target URLs
    paths = read_paths(args.wordlist)
    urls = build_urls(args.url, paths)

    # Buksan ang output file bago mag-probe para mag-fail fast (exit 1) kung invalid o unwritable
    out_file = None
    if args.output is not None:
        try:
            # Gumawa ng missing parent directories at i-overwrite ang existing output file
            args.output.parent.mkdir(parents=True, exist_ok=True)
            out_file = args.output.open("w", encoding="utf-8")
        except OSError as exc:
            print(f"[ERROR]: cannot open output file {args.output}: {exc}", file=sys.stderr)
            sys.exit(1)

    hits = 0  # Counter ng matching hits na ina-update lang sa main thread

    # Laging isara ang out_file paglabas, kahit magka-exception o mag-KeyboardInterrupt
    try:
        # Laktawan ang pool creation kung walang target URLs
        if urls:
            # Iwasan ang sobrang idle threads kung mas kaunti ang URLs kaysa --threads
            max_workers = min(args.threads, len(urls))

            # Awtomatikong sinasara at hinihintay matapos ang worker threads paglabas ng block
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                # I-queue agad ang lahat ng probe tasks; Future tickets muna ang hawak natin
                futures = [
                    executor.submit(probe_url, url, timeout=args.timeout)
                    for url in urls
                ]

                # Iproseso ang resulta habang natatapos (hindi laging paths.txt order) sa main thread
                for future in as_completed(futures):
                    result = future.result()  # Kunin ang dict; re-raises unhandled worker exceptions
                    status = result["status"]  # HTTP status code o None kung transport failure
                    url_tested = result["url"]  # Target URL na na-probe
                    err = result["error"]  # Error message o None
                    meta = format_meta(result)  # I-format ang length at redirect metadata kung meron

                    if status is None:
                        # Transport/network failure (walang HTTP headers/redirect metadata)
                        emit_line(f"[ERROR]: {url_tested} {err}", out_file)
                    elif status in status_codes:
                        # Ligtas i-increment nang walang Lock dahil main thread lang ang gumagalaw nito
                        hits += 1
                        emit_line(f"[HIT] {status}{meta} > {url_tested}", out_file)
                    elif not args.only_hits:
                        # Itinatago ang non-hit HTTP codes kapag naka-enable ang --only-hits
                        if status == 404:
                            emit_line(f"[404]{meta} {url_tested}", out_file)
                        elif err:
                            # Isama lang ang err kung may laman talaga para walang stray None
                            emit_line(f"{status}{meta} {url_tested} {err}", out_file)
                        else:
                            emit_line(f"{status}{meta} {url_tested}", out_file)

        # Huling summary gamit ang kabuuang target URLs
        summary = f"Summary: {hits} hits out of {len(urls)} urls"
        emit_line(summary, out_file)
    finally:
        if out_file is not None:
            # I-flush at i-release ang file descriptor
            out_file.close()
