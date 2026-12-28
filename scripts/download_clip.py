"""Download the pinned quantized CLIP encoders and tokenizer for local recognition."""
import argparse
import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

REPO = "Xenova/clip-vit-base-patch32"
REVISION = "6ef1ebc8b0766a7a8d11b146462c99cdf74dd22d"
FILES = {
    "onnx/vision_model_quantized.onnx": "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299",
    "onnx/text_model_quantized.onnx": "73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a",
    "tokenizer.json": None,
}


def download(folder):
    folder = Path(folder)
    for name, checksum in FILES.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        def valid(path):
            if not path.is_file():
                return False
            if not checksum:
                return True
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            return digest.hexdigest() == checksum
        if valid(target):
            continue
        partial = target.with_suffix(target.suffix + ".part")
        url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}?download=true"
        print("Downloading", name, flush=True)
        if checksum:
            # Range requests avoid long stalls on slow model hosting connections.
            with requests.get(url, headers={"Range": "bytes=0-0"}, stream=True, timeout=(20, 60)) as response:
                response.raise_for_status()
                size = int(response.headers["Content-Range"].split("/")[-1])
            step = 8 * 1024 * 1024
            ranges = [(start, min(start + step, size) - 1) for start in range(0, size, step)]

            def fetch(bounds):
                start, end = bounds
                part = target.with_name(target.name + f".range-{start}-{end}")
                if part.exists() and part.stat().st_size == end - start + 1:
                    return part
                for attempt in range(3):
                    try:
                        with requests.get(url, headers={"Range": f"bytes={start}-{end}"},
                                          stream=True, timeout=(20, 120)) as response:
                            response.raise_for_status()
                            if response.status_code != 206 or response.headers.get("Content-Range") != f"bytes {start}-{end}/{size}":
                                raise ValueError("Server did not honor the byte range")
                            with part.open("wb") as stream:
                                for chunk in response.iter_content(1024 * 1024):
                                    stream.write(chunk)
                        if part.stat().st_size != end - start + 1:
                            raise ValueError("Incomplete model range")
                        return part
                    except (requests.RequestException, ValueError):
                        if attempt == 2:
                            raise
            with ThreadPoolExecutor(max_workers=6) as pool:
                parts = list(pool.map(fetch, ranges))
            with partial.open("wb") as output:
                for part in parts:
                    with part.open("rb") as source:
                        for chunk in iter(lambda: source.read(1024 * 1024), b""):
                            output.write(chunk)
            if valid(partial):
                for part in parts:
                    part.unlink()
        else:
            with requests.get(url, stream=True, timeout=(20, 120)) as response:
                response.raise_for_status()
                partial.write_bytes(response.content)
        if not valid(partial):
            raise ValueError(f"Checksum mismatch for {name}")
        partial.replace(target)
    print("CLIP ready:", folder, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/.runtime/models/clip-int8"))
    download(parser.parse_args().output)
