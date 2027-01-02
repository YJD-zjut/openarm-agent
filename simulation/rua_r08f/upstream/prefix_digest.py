# Copyright 2026 PyRUA-Lean Contributors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0

"""Extracted unchanged from PyRUA-Lean duplex_runtime.py. Module imports narrowed."""
import hashlib
from typing import Any


def _messages_prefix_digest(messages: list[dict[str, Any]]) -> bytes:
    """Deterministic SHA-256 digest of a message list prefix for anchor validation."""
    h = hashlib.sha256()
    h.update(f"n={len(messages)};".encode("ascii"))
    for msg in messages:
        h.update(str(msg.get("role", "")).encode("utf-8", "surrogatepass"))
        h.update(b"\x00")
        content = msg.get("content")
        if isinstance(content, str):
            h.update(b"S")
            h.update(content.encode("utf-8", "surrogatepass"))
        elif isinstance(content, list):
            h.update(f"L{len(content)}:".encode("ascii"))
            for part in content:
                if isinstance(part, dict):
                    ptype = str(part.get("type", ""))
                    h.update(ptype.encode("utf-8", "surrogatepass"))
                    h.update(b"\x01")
                    if ptype == "text":
                        h.update(str(part.get("text", "")).encode("utf-8", "surrogatepass"))
                    elif ptype == "image_url":
                        iu = part.get("image_url")
                        url = iu.get("url", "") if isinstance(iu, dict) else str(iu)
                        h.update(str(url).encode("utf-8", "surrogatepass"))
                        if isinstance(iu, dict) and "content_hash" in iu:
                            h.update(b"\x07")
                            h.update(str(iu["content_hash"]).encode("utf-8", "surrogatepass"))
                    else:
                        h.update(repr(part).encode("utf-8", "surrogatepass"))
                else:
                    h.update(repr(part).encode("utf-8", "surrogatepass"))
                h.update(b"\x02")
        else:
            h.update(b"O")
            h.update(repr(content).encode("utf-8", "surrogatepass"))
        extra_keys = sorted(k for k in msg.keys() if k not in ("role", "content"))
        for k in extra_keys:
            h.update(b"\x04")
            h.update(str(k).encode("utf-8", "surrogatepass"))
            h.update(b"=")
            h.update(repr(msg[k]).encode("utf-8", "surrogatepass"))
        h.update(b"\x03")
    return h.digest()
