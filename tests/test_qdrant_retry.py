"""Dropped Qdrant connections are retried (bounded); other errors are not."""
import httpx
import pytest
from qdrant_client.http.exceptions import ResponseHandlingException

from harness.stores import mem0_store as M

REQ = httpx.Request("PUT", "http://qdrant:6333/collections/x")


def test_dropped_connection_is_retried(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    calls = []

    def flaky(req):
        calls.append(req)
        if len(calls) < 3:
            raise ResponseHandlingException(httpx.RemoteProtocolError("Server disconnected without sending a response."))
        return httpx.Response(200, request=req)

    before = M.qdrant_retries_used
    assert M._retry_transport(REQ, flaky).status_code == 200
    assert len(calls) == 3 and M.qdrant_retries_used == before + 2


def test_retries_are_bounded_and_other_errors_pass_through(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    n = []

    def down(req):
        n.append(1)
        raise ResponseHandlingException(httpx.ConnectError("refused"))

    with pytest.raises(ResponseHandlingException):
        M._retry_transport(REQ, down)
    assert len(n) == M.QDRANT_RETRIES + 1

    def bad(req):
        n.append(2)
        raise ResponseHandlingException(ValueError("validation"))

    with pytest.raises(ResponseHandlingException):
        M._retry_transport(REQ, bad)
    assert n.count(2) == 1


def test_shared_client_has_the_retry_middleware(monkeypatch):
    monkeypatch.setattr(M, "_client", None)
    c = M._qdrant({"qdrant_host": "localhost", "qdrant_port": 1})
    try:
        seen = []
        c.http.client._client.send = lambda req, **kw: (_ for _ in ()).throw(httpx.RemoteProtocolError("drop")) \
            if not seen.append(1) and len(seen) < 2 else httpx.Response(200, json={"result": {"exists": True}, "status": "ok", "time": 0}, request=req)
        monkeypatch.setattr("time.sleep", lambda s: None)
        assert c.collection_exists("x") is True and len(seen) == 2
    finally:
        monkeypatch.setattr(M, "_client", None)
