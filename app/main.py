"""Entry point: ``python -m app.main``."""

from __future__ import annotations

import argparse
import sys

from . import paths, server as srv


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fiw2", description="固收工作台 V2")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1，仅本机）")
    parser.add_argument("--port", type=int, default=None, help="端口（默认取 tools.json）")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    parser.add_argument("--version", action="store_true", help="显示版本")
    args = parser.parse_args(argv)
    if args.version:
        print(f"固收工作台 V2 {paths.read_version()}")
        return 0
    return srv.run_server(host=args.host, port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    sys.exit(main())
