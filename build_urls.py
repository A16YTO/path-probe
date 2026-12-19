def build_urls(base_url, paths):
    """Combine a base URL with candidate paths, avoiding double or missing slashes."""
    urls = []
    # Strip trailing slashes once so every joined URL has a single '/' separator
    cleaned = base_url.rstrip("/")

    for path in paths:
        # Strip leading slashes on each path so "/login" doesn't produce "//login"
        urls.append(f"{cleaned}/{path.lstrip('/')}")

    return urls


if __name__ == "__main__":
    # Quick local check with mixed leading/trailing slashes and nested paths
    base_url = "http://127.0.0.1:8000/"
    paths = ["admin", "/login", "api/v1"]
    print(build_urls(base_url, paths))
