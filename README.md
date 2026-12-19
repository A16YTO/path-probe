# path_probe

Small CLI path-enumeration utility that probes candidate paths from a wordlist against a base URL and summarizes matching HTTP status codes.

## Usage

```bash
python3 path_probe.py --url http://127.0.0.1:8000/
python3 path_probe.py --url http://127.0.0.1:8000/ --only-hits
```
