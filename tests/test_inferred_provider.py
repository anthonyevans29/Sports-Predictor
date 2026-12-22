"""The Claude API plug (src/private/provider_claude.py; lane inferred-layer, PR 2; addenda 376 item 1(a) and 634 items
2(g), 2(h), 2(l) and 2(m); docs/specs/inferred-layer.md sections 1.1, 3.3 and 6). NOTHING IS SENT TO THE PROVIDER: the
POST is a fake, or the real `requests` session against a throwaway server on 127.0.0.1. The key is a made-up word.

Pins: the body's five keys and its golden bytes; one POST whatever comes back; the key read from systemd's credential
alone and shown nowhere; which answers carry counts and which keep their bound; no word of an answer in a cause."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests

from src.private import provider_claude as pc
from src.private import store

MODEL = "example-model-1"
SECRET = "made-up-word-for-the-tests"
KEY = pc.Key(SECRET)
NAME = "Zebediah Quillfeather"                                        # invented; it must reach no cause and no repr
SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"], "additionalProperties": False}
USAGE = {"input_tokens": 900, "cache_creation_input_tokens": None, "cache_read_input_tokens": None,
         "output_tokens": 120, "output_tokens_details": {"thinking_tokens": 70}}


def body(**over):
    kw = {"system": "Read.\n", "user": '{"page":"\u00c9t\u00e9"}', "schema": SCHEMA, "max_tokens": 64,
          "effort": "medium", "model": MODEL}
    return pc.body(**{**kw, **over})


def message(**over):
    base = {"id": "msg_1", "type": "message", "role": "assistant", "model": MODEL, "stop_reason": "end_turn",
            "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": f'{{"a":"{NAME}"}}'}],
            "usage": dict(USAGE)}
    return {k: v for k, v in {**base, **over}.items() if v is not ...}


def response(status=200, content=b"", headers=None):
    r = requests.Response()
    r.status_code = status
    r.headers.update({"request-id": "req_abc123", **(headers or {})})
    r.raw = io.BytesIO(content if isinstance(content, bytes) else json.dumps(content).encode())
    return r


class Post:
    """A stand-in for a session's post: it records each call and gives one answer, or raises it."""

    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def __call__(self, url, **kw):
        self.calls.append((url, kw))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def ask(answer, sent=None):
    """The Reply to one answer. Whatever it is: one POST, and nothing of the answer or of the key in its repr."""
    post = Post(answer)
    reply = pc.send(body() if sent is None else sent, KEY, MODEL, post=post)
    assert len(post.calls) == 1
    assert NAME not in repr(reply) and SECRET not in repr(reply)
    return reply


# ---- the body -------------------------------------------------------------------------------------------------------

# {the plug's VERSION: the sha256 of body()'s bytes on one fixed input}. A row is added, never changed.
GOLDEN = {1: "a4e84b2bf67683154af7a3998ded1287221e97c32fd2621214768a59df065cd9"}


def test_the_golden_body():
    got = hashlib.sha256(body()).hexdigest()
    assert GOLDEN.get(pc.VERSION) == got, (
        f"the same input gives another body ({got}). Bump provider_claude.VERSION and add its row here: the version is "
        "a part of the lineage, and another body is another lineage (634 item 2(m))")


def test_the_body_holds_five_keys_and_nothing_the_rulings_keep_out():
    sent = json.loads(body())
    assert sent == {"model": MODEL, "max_tokens": 64, "system": "Read.\n",
                    "messages": [{"role": "user", "content": '{"page":"\u00c9t\u00e9"}'}],
                    "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}}}
    for word in (b"tools", b"tool_choice", b"cache_control", b"temperature", b"top_p", b"top_k", b"metadata",
                 b"stream", b"fallbacks"):
        assert word not in body()
    assert "\u00c9t\u00e9".encode() in body()                         # UTF-8, not an escape


@pytest.mark.parametrize("bad", [None, "", "a model", "model|1", "model/1", "model_1", "-model", "model\n", "m" * 101,
                                 5])
def test_a_model_that_is_not_a_plain_name_is_refused(bad):
    with pytest.raises(store.Refused, match="the model must be named"):
        body(model=bad)


# ---- the key --------------------------------------------------------------------------------------------------------

@pytest.fixture
def credentials(tmp_path):
    folder = tmp_path / "credentials"
    folder.mkdir()
    return folder


def shown(e):
    """The whole traceback of an exception, with every frame's locals and the exceptions behind it."""
    return "".join(traceback.TracebackException(e.type, e.value, e.tb, capture_locals=True).format()) + repr(
        e.value.__context__)


@pytest.mark.parametrize("end", ["", "\n"])
def test_the_key_is_read_from_the_credential(credentials, end):
    (credentials / "anthropic-api-key").write_text(SECRET + end)
    key = pc.read_key({"CREDENTIALS_DIRECTORY": str(credentials)})
    assert key.header() == f"Bearer {SECRET}"


def test_the_key_prints_as_a_word_and_never_as_itself():
    for text in (repr(KEY), str(KEY), f"{KEY}", "%s %r" % (KEY, KEY), repr({"k": [KEY]}), format(KEY)):
        assert "[key]" in text and SECRET not in text
    assert not hasattr(KEY, "__dict__")


def test_the_key_is_never_taken_from_an_environment_or_an_env_file(credentials, tmp_path, monkeypatch):
    """634 item 2(h): "It is in no unit's environment, not in host.env and not in the checkout's .env"."""
    c = store._hosting("sp_common")
    (tmp_path / "host.env").write_text(f"ANTHROPIC_API_KEY={SECRET}\n")
    monkeypatch.setattr(c, "HOST_ENV", tmp_path / "host.env")
    monkeypatch.setattr(c, "_DOTENV_CACHE", {"ANTHROPIC_API_KEY": SECRET})
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    with pytest.raises(store.Refused, match="CREDENTIALS_DIRECTORY is unset"):
        pc.read_key()
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(credentials))
    with pytest.raises(store.Refused, match="there is no such file"):
        pc.read_key()
    (credentials / "anthropic-api-key").write_text("another-made-up-word")
    assert pc.read_key().header() == "Bearer another-made-up-word"


@pytest.mark.parametrize("content, why", [
    (b"", "it is empty"), (b"\n", "it is empty"), (SECRET.encode() + b"\n\n", "more than one line"),
    (SECRET.encode() + b"\nsecond", "more than one line"), (SECRET.encode() + b" ", "outside visible ASCII"),
    (SECRET.encode() + b"\r\n", "outside visible ASCII"), (b"\xef\xbb\xbf" + SECRET.encode(), "outside visible ASCII"),
    (SECRET.encode() + b"\x00", "outside visible ASCII"), (SECRET.encode() + b"\xe9", "outside visible ASCII")])
def test_a_credential_that_is_not_one_plain_line_is_refused_and_not_shown(credentials, content, why):
    (credentials / "anthropic-api-key").write_bytes(content)
    env = {"CREDENTIALS_DIRECTORY": str(credentials)}
    with pytest.raises(store.Refused, match=why) as e:
        pc.read_key(env)
    del content                                                       # this frame's own copy
    assert SECRET not in shown(e)


def test_a_credential_that_cannot_be_read_is_refused(credentials):
    (credentials / "anthropic-api-key").mkdir()
    with pytest.raises(store.Refused, match=r"cannot be read \(IsADirectoryError\)"):
        pc.read_key({"CREDENTIALS_DIRECTORY": str(credentials)})


# ---- one POST -------------------------------------------------------------------------------------------------------

def test_what_is_posted():
    post, sent = Post(response(content=message())), body()
    reply = pc.send(sent, KEY, MODEL, post=post)
    [(url, kw)] = post.calls
    assert url == "https://api.anthropic.com/v1/messages" and kw.pop("data") is sent
    assert kw == {"headers": {"Authorization": f"Bearer {SECRET}", "anthropic-version": "2026-10-21",
                              "content-type": "application/json"},
                  "timeout": (pc.CONNECT_S, pc.READ_S), "allow_redirects": False, "stream": True}
    assert reply == pc.Reply(None, None, f'{{"a":"{NAME}"}}', 900, 120, 70, MODEL, "end_turn", "req_abc123")


@pytest.mark.parametrize("status, word", [
    (400, "invalid_request_error"), (401, "authentication_error"), (402, "billing_error"), (403, "permission_error"),
    (404, "not_found_error"), (409, "conflict_error"), (413, "request_too_large"), (429, "rate_limit_error"),
    (500, "api_error"), (504, "timeout_error"), (529, "overloaded_error")])
def test_an_http_error_is_one_post_and_keeps_the_bound(status, word):
    """Failed with no counts, so the reservation keeps its bound (spec 1.1). The message is never repeated."""
    error = {"type": "error", "error": {"type": word, "message": f"about {NAME}"}, "usage": USAGE}
    assert ask(response(status, error)) == pc.Reply("failed", f"HTTP {status} {word}", request_id="req_abc123")


@pytest.mark.parametrize("content", [b"", b"<html>", b"[]", {"error": NAME}, {"error": {"type": NAME}},
                                     {"error": {"type": ["api_error"]}}, {"error": {}}, b"\xff"])
def test_an_error_of_another_form_gives_its_status_alone(content):
    assert ask(response(502, content)).cause == "HTTP 502"


@pytest.mark.parametrize("status", [201, 204, 206])
def test_only_200_is_an_answer(status):
    reply = ask(response(status, message()))
    assert (reply.outcome, reply.cause, reply.text, reply.input_tokens) == ("failed", f"HTTP {status}", None, None)


@pytest.mark.parametrize("error", [requests.ConnectTimeout, requests.ReadTimeout, requests.ConnectionError,
                                   requests.exceptions.SSLError, ValueError, RuntimeError])
def test_an_exception_is_one_post_and_is_told_by_its_class_name(error, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    reply = ask(error(f"the headers were {KEY.header()} and the page said {NAME}"))
    assert reply == pc.Reply("failed", f"no answer ({error.__name__})")
    out = capsys.readouterr()
    assert SECRET not in caplog.text + out.out + out.err


def test_an_answer_that_breaks_off_keeps_the_bound():
    class Broken(io.BytesIO):
        def read(self, *a):
            raise OSError(f"{SECRET} {NAME}")
    r = response()
    r.raw = Broken()
    assert ask(r) == pc.Reply("failed", "HTTP 200, an answer not read to its end (OSError)", request_id="req_abc123")


def test_an_answer_past_the_limit_is_not_read_on(monkeypatch):
    monkeypatch.setattr(pc, "MAX_ANSWER_BYTES", 100_000)
    r = response(content=b" " * 900_000)
    raw = r.raw
    reply = ask(r)
    assert reply == pc.Reply("failed", "an answer over 100000 bytes", request_id="req_abc123")
    assert raw.closed


# ---- the answer -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("over, cause", [
    ({"stop_reason": "max_tokens"}, "stopped: max_tokens"),
    ({"stop_reason": "model_context_window_exceeded"}, "stopped: model_context_window_exceeded"),
    ({"stop_reason": "schema_enforcement_failed", "content": []}, "stopped: schema_enforcement_failed"),
    ({"stop_reason": "tool_use"}, "stopped: tool_use"), ({"stop_reason": "pause_turn"}, "stopped: pause_turn"),
    ({"stop_reason": "stop_sequence"}, "stopped: stop_sequence"),
    ({"stop_reason": NAME}, "stopped: a reason that is not documented"),
    ({"stop_reason": None}, "stopped: a reason that is not documented"),
    ({"stop_reason": ["end_turn"]}, "stopped: a reason that is not documented"),
    ({"stop_reason": ...}, "stopped: a reason that is not documented"),
    ({"model": "example-model-2"}, "served by another model than the one asked for"),
    ({"model": MODEL + "-20260101"}, "served by another model than the one asked for"),
    ({"model": "example-model-2", "stop_reason": "refusal"}, "served by another model than the one asked for"),
    ({"model": None}, "served by another model than the one asked for"),
    ({"model": f"{NAME} 1"}, "served by another model than the one asked for"),
    ({"content": []}, "no text block"), ({"content": None}, "no text block"), ({"content": ...}, "no text block"),
    ({"content": [{"type": "thinking", "thinking": NAME}]}, "no text block"),
    ({"content": [{"type": "text", "text": None}]}, "no text block"), ({"content": [NAME]}, "no text block"),
    ({"content": [{"type": "text", "text": NAME}] * 2}, "more than one text block")])
def test_an_answer_with_no_usable_text_is_failed_with_its_counts(over, cause):
    reply = ask(response(content=message(**over)))
    assert (reply.outcome, reply.cause, reply.text) == ("failed", cause, None)
    assert (reply.input_tokens, reply.output_tokens, reply.thinking_tokens) == (900, 120, 70)
    assert reply.stop_reason in pc.STOP_REASONS or reply.stop_reason is None


def test_the_provider_s_refusal_keeps_its_counts():
    reply = ask(response(content=message(stop_reason="refusal", stop_details={"explanation": NAME})))
    assert reply == pc.Reply("refused", "the provider's refusal", None, 900, 120, 70, MODEL, "refusal", "req_abc123")


@pytest.mark.parametrize("usage", [
    ..., None, [], {}, "900", {**USAGE, "input_tokens": None}, {**USAGE, "input_tokens": -1},
    {**USAGE, "input_tokens": 9.5}, {**USAGE, "input_tokens": "900"}, {**USAGE, "input_tokens": True},
    {**USAGE, "output_tokens": None}, {**USAGE, "output_tokens": 1.0}, {**USAGE, "cache_read_input_tokens": "3"},
    {**USAGE, "cache_creation_input_tokens": False}, {**USAGE, "output_tokens": 2**63},
    {**USAGE, "input_tokens": 2**63 - 1, "cache_read_input_tokens": 1}])             # wider than the ledger can hold
def test_an_answer_with_no_whole_counts_keeps_the_bound(usage):
    assert ask(response(content=message(usage=usage))) == pc.Reply(
        "failed", "no usage block with whole counts", request_id="req_abc123")


@pytest.mark.parametrize("raw", [b"", b"not json", b"[1]", b"null", b'"text"', b"\xff\xfe{}", b"[" * 99_999])
def test_an_answer_that_is_not_a_json_object_keeps_the_bound(raw):
    assert ask(response(content=raw)) == pc.Reply("failed", "the answer is not a JSON object", request_id="req_abc123")


def test_the_settled_input_is_the_sum_of_the_three_fields():
    """Spec 1.1: "input as the sum of `input_tokens`, `cache_creation_input_tokens` and `cache_read_input_tokens`"."""
    full = {"input_tokens": 5, "cache_creation_input_tokens": 70, "cache_read_input_tokens": 600, "output_tokens": 8}
    reply = ask(response(content=message(usage=full)))
    assert (reply.input_tokens, reply.output_tokens, reply.thinking_tokens) == (675, 8, None)
    bare = ask(response(content=message(usage={"input_tokens": 5, "output_tokens": 0})))
    assert (bare.outcome, bare.input_tokens, bare.output_tokens) == (None, 5, 0)


@pytest.mark.parametrize("header, kept", [("req_011AbC-x", "req_011AbC-x"), (f"{NAME}", None), ("", None),
                                          ("a" * 129, None)])
def test_a_request_id_is_kept_only_when_it_looks_like_one(header, kept):
    assert ask(response(content=message(), headers={"request-id": header})).request_id == kept


# ---- the real session, against a server on this machine -------------------------------------------------------------

@pytest.fixture
def server(monkeypatch):
    """A server on 127.0.0.1 in the provider's place. `script` is what it does with a POST; `seen` is what it got."""
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            srv = self.server
            srv.seen.append((self.path, dict(self.headers), self.rfile.read(int(self.headers["Content-Length"]))))
            srv.script(self)

        def do_GET(self):
            self.server.seen.append((self.path, dict(self.headers), None))
            self.send_error(404)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)              # a second POST would be seen while one waits
    srv.seen = []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(pc, "URL", f"http://127.0.0.1:{srv.server_port}/v1/messages")
    yield srv
    srv.shutdown()
    srv.server_close()


def answers(status, content, **headers):
    def script(handler):
        raw = json.dumps(content).encode()
        handler.send_response(status)
        for k, v in {"Content-Length": str(len(raw)), "request-id": "req_abc123", **headers}.items():
            handler.send_header(k, v)
        handler.end_headers()
        handler.wfile.write(raw)
    return script


def test_the_real_session_sends_the_hashed_bytes_and_our_own_header(server, monkeypatch, tmp_path, caplog, capfd):
    """A ~/.netrc entry for the host and a proxy variable are on this machine, and neither is used. urllib3 logs at
    DEBUG throughout, and the key is in no line of it."""
    netrc = tmp_path / "netrc"
    netrc.write_text("machine 127.0.0.1 login someone password else\n")
    netrc.chmod(0o600)
    monkeypatch.setenv("NETRC", str(netrc))
    for name in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    caplog.set_level(logging.DEBUG)
    caplog.set_level(logging.DEBUG, logger="urllib3")
    server.script = answers(200, message())
    sent = body()
    reply = pc.send(sent, KEY, MODEL)
    assert (reply.outcome, reply.input_tokens, reply.request_id) == (None, 900, "req_abc123")
    [(path, headers, got)] = server.seen
    assert path == "/v1/messages" and hashlib.sha256(got).digest() == hashlib.sha256(sent).digest()
    assert headers["Authorization"] == f"Bearer {SECRET}" and headers["anthropic-version"] == "2026-10-21"
    assert headers["content-type"] == "application/json" and "x-api-key" not in {k.lower() for k in headers}
    out = capfd.readouterr()
    assert "urllib3" in {r.name.split(".")[0] for r in caplog.records}
    assert SECRET not in caplog.text + out.out + out.err


@pytest.mark.parametrize("status", [429, 500, 529])
def test_the_real_session_sends_once_on_an_error(server, status):
    server.script = answers(status, {"error": {"type": "api_error"}}, **{"Retry-After": "0"})
    assert pc.send(body(), KEY, MODEL).cause == f"HTTP {status} api_error"
    assert len(server.seen) == 1


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("location", ["/elsewhere", "http://["])
def test_the_real_session_follows_no_redirect(server, status, location):
    server.script = answers(status, {}, Location=location)
    reply = pc.send(body(), KEY, MODEL)
    assert reply == pc.Reply("failed", f"HTTP {status}, a redirect that was not followed", request_id="req_abc123")
    assert len(server.seen) == 1


def test_a_redirect_s_body_is_not_read_past_the_limit(server, monkeypatch):
    monkeypatch.setattr(pc, "MAX_ANSWER_BYTES", 1000)
    size, stopped = 64_000_000, threading.Event()

    def script(handler):
        handler.send_response(302)
        handler.send_header("Location", "/elsewhere")
        handler.send_header("Content-Length", str(size))
        handler.end_headers()
        try:
            for _ in range(size // 1_000_000):
                handler.wfile.write(b"x" * 1_000_000)
        except OSError:                                               # the reader hung up
            stopped.set()
    server.script = script
    assert pc.send(body(), KEY, MODEL).cause == "HTTP 302, a redirect that was not followed"
    assert stopped.wait(5) and len(server.seen) == 1


def test_the_real_session_checks_the_certificate_and_takes_no_setting_of_the_machine(monkeypatch):
    """What reaches the last step before the network, with a CA file and a proxy named in the environment."""
    for name in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        monkeypatch.setenv(name, "/nowhere/ca.pem")
    monkeypatch.setenv("https_proxy", "http://127.0.0.1:9")
    seen, closed = [], []

    def last_step(self, request, **kw):
        seen.append((request, kw))
        return response(content=message())
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", last_step)
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "close", lambda self: closed.append(self))
    assert pc.send(body(), KEY, MODEL).outcome is None
    [(request, kw)] = seen
    assert (request.method, request.url) == ("POST", "https://api.anthropic.com/v1/messages")
    assert kw["verify"] is True and not kw["cert"] and not kw["proxies"] and closed


def test_the_real_session_sends_once_when_the_connection_drops(server):
    server.script = lambda handler: handler.connection.close()
    reply = pc.send(body(), KEY, MODEL)
    assert (reply.outcome, reply.input_tokens) == ("failed", None) and reply.cause.startswith("no answer (")
    assert len(server.seen) == 1


def test_the_real_session_sends_once_on_a_timeout(server, monkeypatch):
    monkeypatch.setattr(pc, "READ_S", 0.2)
    done = threading.Event()
    server.script = lambda handler: done.wait(5)
    try:
        assert pc.send(body(), KEY, MODEL) == pc.Reply("failed", "no answer (ReadTimeout)")
    finally:
        done.set()
    assert len(server.seen) == 1
