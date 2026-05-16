"""Minimal OBS Studio WebSocket v5 check: gate AHK launches on active recording."""

from __future__ import annotations

import base64
import hashlib
import json
import uuid
from typing import Any

import websocket  # websocket-client


def _auth_response(password: str, salt: str, challenge: str) -> str:
    secret_b64 = base64.b64encode(hashlib.sha256((password + salt).encode("utf-8")).digest()).decode(
        "utf-8"
    )
    combo = secret_b64 + challenge
    return base64.b64encode(hashlib.sha256(combo.encode("utf-8")).digest()).decode("utf-8")


def _recv_identified(ws) -> None:
    while True:
        msg = json.loads(ws.recv())
        op = msg.get("op")
        if op == 2:
            return


def _recv_request_response(ws, request_id: str) -> dict[str, Any]:
    while True:
        msg = json.loads(ws.recv())
        if msg.get("op") != 7:
            continue
        d = msg.get("d") if isinstance(msg.get("d"), dict) else {}
        if d.get("requestId") == request_id:
            return d


def obs_recording_active(*, host: str, port: int, password: str) -> bool:
    url = f"ws://{host}:{port}"
    ws = websocket.create_connection(url, timeout=10)
    try:
        hello = json.loads(ws.recv())
        if hello.get("op") != 0:
            raise RuntimeError(f"OBS Hello expected; got op={hello.get('op')}")
        d = hello["d"]
        identifies: dict[str, Any] = {"rpcVersion": d.get("rpcVersion", 1)}
        auth = d.get("authentication") if isinstance(d, dict) else None
        if isinstance(auth, dict) and auth.get("challenge"):
            cid = auth.get("salt") or ""
            ch = auth.get("challenge") or ""
            identifies["authentication"] = _auth_response(password or "", cid, ch)
        ws.send(json.dumps({"op": 1, "d": identifies}))
        _recv_identified(ws)
        rid = str(uuid.uuid4())
        ws.send(json.dumps({"op": 6, "d": {"requestType": "GetRecordStatus", "requestId": rid}}))
        body = _recv_request_response(ws, rid)
        st = body.get("requestStatus")
        rd = body.get("responseData") if isinstance(body.get("responseData"), dict) else {}
        ok = isinstance(st, dict) and bool(st.get("result"))
        return ok and bool(rd.get("outputActive"))
    finally:
        ws.close()
