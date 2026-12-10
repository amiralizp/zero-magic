"""Entrypoint for `python -m app.worker`."""

from __future__ import annotations

from app.config import Settings
from app.repositories.factory import build_repository
from app.worker.loop import _build_parser, run_loop


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    settings = Settings.from_env()
    store = build_repository(settings)
    try:
        run_loop(
            store,
            settings,
            once=args.once,
            interval_seconds=args.interval_seconds,
            repo_root=args.repo_root,
            opencode_cmd=args.opencode_cmd,
        )
    finally:
        close = getattr(store, "close", None)
        if callable(close):
            close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
