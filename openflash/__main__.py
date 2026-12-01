"""CLI entry: python -m openflash"""

from __future__ import annotations

import argparse

import uvicorn

from openflash.config import settings


def main() -> None:
    parser = argparse.ArgumentParser(description="OpenFlash CAN research platform")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    uvicorn.run(
        "openflash.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
