"""Step 1: download the datasets and verify they're exactly the files we expect.

    docker compose --profile ml run --rm ml python -m ml.download_data

The SHA-256 check guarantees everyone trains on byte-identical data. If a host changes
or corrupts a file, the pipeline stops instead of silently producing different results.
"""

import hashlib
import sys
import urllib.error
import urllib.request

from ml.config import RAW_DIR, SOURCES, DatasetSource


def sha256_of(path_bytes: bytes) -> str:
    return hashlib.sha256(path_bytes).hexdigest()


def fetch(source: DatasetSource) -> bool:
    """Download one file if needed. Returns True when a verified copy is in place."""
    target = RAW_DIR / source.filename
    if target.exists():
        digest = sha256_of(target.read_bytes())
        if digest == source.sha256:
            print(f"✓ {source.name}: already present and verified")
            return True
        print(f"✗ {source.name}: {target.name} exists but its checksum is wrong; replacing it")
    print(f"↓ {source.name}: downloading {source.url}")
    request = urllib.request.Request(  # noqa: S310 - fixed https URLs from config.py
        source.url, headers={"User-Agent": "intervo-ml/1.0"}
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 - fixed https URLs
            data = response.read()
    except urllib.error.URLError as exc:
        # Some university servers send an incomplete certificate chain, which Python
        # rejects (browsers fix it automatically). We never turn verification off;
        # a manually downloaded file is just as safe because its checksum is verified.
        print(
            f"✗ {source.name}: download failed ({exc.reason}).\n"
            f"  Download it in your browser from:\n    {source.url}\n"
            f"  and save it as backend/ml/data/raw/{source.filename}, then run this again."
        )
        return False
    digest = sha256_of(data)
    if digest != source.sha256:
        print(
            f"✗ {source.name}: checksum mismatch.\n"
            f"  expected {source.sha256}\n  got      {digest}\n"
            "  The file changed at the source. Don't train on it without reviewing the change."
        )
        return False
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    print(f"✓ {source.name}: {len(data):,} bytes, checksum verified ({source.licence})")
    return True


def main() -> None:
    results = [fetch(source) for source in SOURCES]
    if not all(results):
        sys.exit("Some datasets are missing. Follow the instructions above.")


if __name__ == "__main__":
    main()
