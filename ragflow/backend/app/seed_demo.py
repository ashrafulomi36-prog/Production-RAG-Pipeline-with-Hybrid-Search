"""Load the sample documents into the read-only demo workspace.

    python -m app.seed_demo            # add the ones that are missing
    python -m app.seed_demo --replace  # delete and add them all again

Reads ``demo_docs/manifest.json``. With a local backend, the running server indexes
them by itself. On Vercel use the dashboard's "Load sample documents" button instead.
"""

import sys

from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.migrate import ensure_schema
from app.db.session import build_engine
from app.db.tables import Base
from app.rag.extraction import PDF_LOCK
from app.rag.ocr import TesseractOcr
from app.services import demo
from app.services.storage import FileStorage


def main(argv: list[str]) -> int:
    settings = get_settings()
    if not (settings.demo_dir / "manifest.json").is_file():
        print(f"No manifest at {settings.demo_dir}")
        return 1
    engine = build_engine(settings.sqlalchemy_url, serverless=settings.serverless)
    Base.metadata.create_all(engine)
    ensure_schema(engine)
    if not settings.serverless:  # only queue OCR where Tesseract is really installed
        available = TesseractOcr(settings.tessdata_dir, PDF_LOCK).available()
        settings = settings.model_copy(update={"ocr_enabled": available})
    with sessionmaker(engine, expire_on_commit=False)() as session:
        for name, outcome in demo.seed(session, settings, FileStorage(settings.upload_dir), replace="--replace" in argv):
            print(f"{outcome:9} {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(argv := sys.argv[1:]))
