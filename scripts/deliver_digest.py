#!/usr/bin/env python3
"""兼容旧入口；投递实现统一在 news/scripts/deliver_digest.py。"""
import importlib.util
from pathlib import Path

_path = Path(__file__).resolve().parents[1] / 'news' / 'scripts' / 'deliver_digest.py'
_spec = importlib.util.spec_from_file_location('_news_deliver_digest', _path)
_impl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_impl)
main = _impl.main

if __name__ == '__main__':
    main()
