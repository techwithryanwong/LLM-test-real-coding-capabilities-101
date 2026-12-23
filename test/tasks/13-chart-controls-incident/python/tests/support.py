"""Shared test fixtures: one in-process fake vendor per test run (no rate limit unless a test asks for one)."""
from __future__ import annotations

import os
import threading

os.environ.setdefault("VENDOR_BUCKET", "100000")
os.environ.setdefault("VENDOR_REFILL_PER_S", "100000")

from fakevendor import server  # noqa: E402

_URL = None
_LOCK = threading.Lock()


def vendor_url() -> str:
    global _URL
    with _LOCK:
        if _URL is None:
            srv = server.serve(0)  # builds data/vendor.db on first use (about 10 s)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            _URL = f"http://127.0.0.1:{srv.server_address[1]}"
    return _URL


def client(**kw):
    from chartlab.client import Client
    return Client(base_url=vendor_url(), **kw)


_LIB = None


def charts():
    global _LIB
    if _LIB is None:
        from chartlab import library
        _LIB = library.load()
    return _LIB
