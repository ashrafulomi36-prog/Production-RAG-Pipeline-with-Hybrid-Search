"""Setup command for optional OCR: ``python -m app.download_ocr``. Needs internet once."""

import hashlib
import sys

import httpx

from app.core.config import get_settings

# Tesseract's fast models (Apache-2.0), at a fixed release.
SOURCE = "https://github.com/tesseract-ocr/tessdata_fast/raw/4.1.0"
CHECKSUMS = {
    "ben": "31163084c279aaebd376216f0c3d5c17ad4b5fee8db49dae79c20000b5de5964",
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
}


def main() -> int:
    folder = get_settings().tessdata_dir
    folder.mkdir(parents=True, exist_ok=True)
    for language, checksum in CHECKSUMS.items():
        name = f"{language}.traineddata"
        print(f"Downloading {name} into {folder} ...")
        content = httpx.get(f"{SOURCE}/{name}", follow_redirects=True, timeout=120).content
        if hashlib.sha256(content).hexdigest() != checksum:
            print(f"{name} is not the expected file; nothing was saved.", file=sys.stderr)
            return 1
        (folder / name).write_bytes(content)
    print("OCR is ready. Restarting the backend is not needed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
