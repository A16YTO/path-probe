import urllib.error  # HTTP/URL exception classes raised by urllib
import urllib.request  # Standard-library HTTP client used to probe target URLs


def probe_url(url, timeout=5.0):
    """Send a single HTTP request and return a normalized result dictionary."""
    try:
        # Open the URL with a per-request timeout; context manager closes the socket
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return {
                "url": url,
                "status": resp.status,  # 2xx/3xx HTTP status code
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        # HTTPError is a subclass of URLError, so catch it first to keep status codes
        return {
            "url": url,
            "status": exc.code,  # e.g., 401, 403, 404, 500
            "error": str(exc),
        }
    except urllib.error.URLError as exc:
        # Transport/DNS/connection failures have no HTTP status code
        return {
            "url": url,
            "status": None,
            "error": str(exc.reason),
        }
    except (TimeoutError, OSError, ValueError) as exc:
        # Fallback for socket timeouts, OS errors, or malformed URL/timeout values
        return {
            "url": url,
            "status": None,
            "error": str(exc) or exc.__class__.__name__,
        }


if __name__ == "__main__":
    # Quick local smoke tests: existing file, missing path, and closed port
    print(probe_url("http://127.0.0.1:8000/admin.html"))
    print(probe_url("http://127.0.0.1:8000/missing"))
    print(probe_url("http://127.0.0.1:8001/admin.html"))
