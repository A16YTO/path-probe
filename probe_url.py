import urllib.error  # Mga exception class ng urllib (HTTPError, URLError)
import urllib.request  # Standard-library HTTP client para sa pag-probe ng URLs


def _parse_content_length(headers):
    """Safely parse Content-Length header as a non-negative int, or None."""
    if headers is None:  # Walang response headers na nakuha
        return None
    raw_length = headers.get("Content-Length")  # Case-insensitive lookup sa HTTPMessage headers
    if raw_length is None:  # Walang Content-Length header ang sagot
        return None
    try:
        value = int(raw_length.strip())  # I-convert sa integer matapos tanggalin ang whitespace
    except (ValueError, AttributeError):  # Hindi valid number o hindi string-like ang header
        return None
    return value if value >= 0 else None  # I-reject ang negative byte lengths


def probe_url(url, timeout=5.0):
    """Send a single HTTP request and return a normalized result dictionary."""
    try:
        # Buksan ang URL na may per-request timeout; sini-close ng context manager ang socket
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            final_url = resp.geturl()  # Final URL matapos ang anumang redirect
            redirect_url = final_url if final_url and final_url != url else None  # Itala lang kung na-redirect
            return {
                "url": url,
                "status": resp.status,  # 2xx/3xx HTTP status code
                "error": None,
                "length": _parse_content_length(resp.headers),  # Byte size kung available
                "redirect_url": redirect_url,  # Redirect target kung nagbago ang URL
            }
    except urllib.error.HTTPError as exc:
        # Subclass ng URLError ang HTTPError, kaya unahin ito para hindi mawala ang status code
        final_url = exc.geturl()  # Final URL kahit non-2xx/3xx ang sagot
        redirect_url = final_url if final_url and final_url != url else None
        try:
            return {
                "url": url,
                "status": exc.code,  # Hal. 401, 403, 404, 500
                "error": str(exc),
                "length": _parse_content_length(exc.headers),  # Subukang kunin ang size ng error body
                "redirect_url": redirect_url,
            }
        finally:
            exc.close()  # Isara ang error response stream para hindi mag-leak ng handles
    except urllib.error.URLError as exc:
        # Transport/DNS/connection errors na walang HTTP status code
        return {
            "url": url,
            "status": None,
            "error": str(exc.reason),
            "length": None,
            "redirect_url": None,
        }
    except (TimeoutError, OSError, ValueError) as exc:
        # Fallback para sa socket timeouts, OS errors, o invalid URL/timeout values
        return {
            "url": url,
            "status": None,
            "error": str(exc) or exc.__class__.__name__,  # Fallback sa class name kung walang text
            "length": None,
            "redirect_url": None,
        }


if __name__ == "__main__":
    # Mabilis na local smoke tests: buhay na path, missing path, at saradong port
    print(probe_url("http://127.0.0.1:8000/admin.html"))
    print(probe_url("http://127.0.0.1:8000/missing"))
    print(probe_url("http://127.0.0.1:8001/admin.html"))
