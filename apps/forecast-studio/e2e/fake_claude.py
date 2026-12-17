"""A stand-in for the Claude API in the end-to-end test: no key, no cost, no internet.

It answers a commentary request with the first facts it was given, word for word, so the answer passes the app's real checker,
and a scenario request with 20 hires in the first forecast month (the app's real code then checks and applies it). A description that
says "from March" is ambiguous to it: it asks its one question first (4.10g2), and translates the request once an answer is there.
The app finds it through ANTHROPIC_BASE_URL, which the Claude library reads by itself: no code of the app is changed for the test.
"""

from __future__ import annotations

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WANTED = ("revenue", "ebitda", "subscription", "payroll")


def _question() -> dict:
    asking = {
        "text": "Is the 20 for March only, or for every month from March?",
        "answers": [
            {"label": "Only in March", "says": "20 hires in March only"},
            {"label": "Every month", "says": "20 hires every month from March"},
        ],
    }
    return {"question": asking, "changes": [], "oneoffs": [], "assumptions": [], "notDone": []}


def _scenario(content: str) -> dict:
    """A scenario request: 20 hires in the first forecast month of the first department, which the request itself names."""
    if "from March" in content and "<answer>" not in content:
        return _question()
    month = re.search(r"Months of the forecast: (\w{3} \d{2})", content).group(1)
    department = re.search(r"Departments:\n([^:\n]+):", content).group(1)
    change = {"driver": "hires", "where": department, "op": "set", "value": 20, "months": [month], "reason": ""}
    return {"question": {"text": "", "answers": []}, "changes": [change], "oneoffs": [], "assumptions": [], "notDone": []}


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802  (the library's name)
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.server.requests.append(body)
        content = body["messages"][0]["content"]
        if "You translate a business scenario" in json.dumps(body.get("system")):
            return self._answer(body, _scenario(content))
        lines = content.split("Facts:\n", 1)[-1].split("\n\n")[0].splitlines()
        facts = dict(line.split(": ", 1) for line in lines if ": " in line)
        bullets = [{"text": facts[i], "facts": [i]} for i in WANTED if i in facts]
        self._answer(body, {"bullets": bullets})

    def _answer(self, body, result: dict) -> None:
        answer = {
            "id": "msg_stand_in",
            "type": "message",
            "role": "assistant",
            "model": body["model"],
            "content": [{"type": "text", "text": json.dumps(result)}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
        }
        data = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class FakeClaude:
    def __init__(self):
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._server.requests = []
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    @property
    def requests(self) -> list:
        return self._server.requests

    def stop(self) -> None:
        self._server.shutdown()
