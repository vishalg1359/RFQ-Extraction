from __future__ import annotations

import argparse
import json
import mimetypes
from pathlib import Path
from urllib import request as urlrequest
from urllib.error import HTTPError, URLError


def build_multipart(files: list[Path], field_name: str = "files") -> tuple[bytes, str]:
    boundary = "----rfq-ingestion-boundary"
    chunks: list[bytes] = []
    for path in files:
        content_type = mimetypes.guess_type(path.name)[0] or "message/rfc822"
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(
            (
                f'Content-Disposition: form-data; name="{field_name}"; filename="{path.name}"\r\n'
                f"Content-Type: {content_type}\r\n\r\n"
            ).encode()
        )
        chunks.append(path.read_bytes())
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload every .eml file in a folder to /ingest-batch")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--url", default="http://localhost:8000/ingest-batch")
    args = parser.parse_args()

    files = sorted(args.folder.glob("*.eml"))
    if not files:
        raise SystemExit(f"No .eml files found in {args.folder}")

    body, content_type = build_multipart(files)
    req = urlrequest.Request(args.url, data=body, method="POST", headers={"Content-Type": content_type})
    try:
        with urlrequest.urlopen(req) as resp:
            payload = resp.read().decode()
    except HTTPError as exc:
        raise SystemExit(f"HTTP {exc.code}: {exc.read().decode()}") from exc
    except URLError as exc:
        raise SystemExit(f"Could not reach {args.url}: {exc}") from exc

    print(json.dumps(json.loads(payload), indent=2))


if __name__ == "__main__":
    main()
