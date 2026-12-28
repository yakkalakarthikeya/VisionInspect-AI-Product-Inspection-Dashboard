"""Download a pinned Florence-2 checkpoint with checksum verification."""
import argparse
import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests

REPO = "florence-community/Florence-2-base-ft"
REVISION = "0b03b6f15a4a211370fb204aee4e7dd48887ea37"
WEIGHT_SHA256 = "ab06dea66b16d5e54513256d64854be2194443452fd0d84353b40a278bf87d42"
WEIGHT_SIZE = 463178864
FILES = ["config.json", "generation_config.json", "processor_config.json", "preprocessor_config.json",
         "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "added_tokens.json",
         "vocab.json", "merges.txt", "audio_tokenizer_config.json"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/.runtime/models/Florence-2-base-ft"))
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    if not 1 <= args.workers <= 8:
        parser.error("--workers must be between 1 and 8")
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    base = f"https://huggingface.co/{REPO}/resolve/{REVISION}"
    for name in FILES:
        target = folder / name
        if target.exists():
            continue
        response = requests.get(f"{base}/{name}?download=true", timeout=(15, 60))
        if response.status_code == 404:
            continue
        response.raise_for_status()
        target.write_bytes(response.content)
    target = folder / "model.safetensors"
    partial = folder / "model.safetensors.part"
    if not target.exists():
        offset = partial.stat().st_size if partial.exists() else 0
        if offset > WEIGHT_SIZE:
            raise ValueError("Partial file exceeds the expected size.")
        # Keep an existing contiguous partial download and fetch the remaining
        # byte ranges independently. Each range is validated before merging.
        size = 32 * 1024 * 1024
        ranges = [(start, min(start + size, WEIGHT_SIZE) - 1)
                  for start in range(offset, WEIGHT_SIZE, size)]

        def fetch_range(bounds):
            start, end = bounds
            segment = folder / f"model.safetensors.range-{start}-{end}"
            if segment.exists() and segment.stat().st_size == end - start + 1:
                return segment
            for attempt in range(3):
                try:
                    headers = {"Range": f"bytes={start}-{end}"}
                    with requests.get(f"{base}/model.safetensors?download=true", headers=headers,
                                      stream=True, timeout=(15, 90)) as response:
                        response.raise_for_status()
                        expected = f"bytes {start}-{end}/{WEIGHT_SIZE}"
                        if response.status_code != 206 or response.headers.get("Content-Range") != expected:
                            raise ValueError("Server did not honor the requested byte range.")
                        with segment.open("wb") as stream:
                            for chunk in response.iter_content(1024 * 1024):
                                if chunk:
                                    stream.write(chunk)
                    if segment.stat().st_size != end - start + 1:
                        raise ValueError("Incomplete byte range.")
                    print(f"Downloaded range {start // 1024**2} MiB", flush=True)
                    return segment
                except (requests.RequestException, ValueError):
                    if attempt == 2:
                        raise
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            segments = list(pool.map(fetch_range, ranges))
        with partial.open("ab") as output:
            for segment in segments:
                with segment.open("rb") as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        output.write(chunk)
        for segment in segments:
            segment.unlink()
        if partial.stat().st_size != WEIGHT_SIZE:
            raise ValueError("Downloaded weight size does not match the published size.")
        digest = hashlib.sha256()
        with partial.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != WEIGHT_SHA256:
            raise ValueError("Downloaded weight checksum does not match.")
        partial.replace(target)
    print("Ready:", folder, flush=True)


if __name__ == "__main__":
    main()
