from __future__ import annotations

import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "tests" / "fixtures"
GOLDENS = PROJECT_ROOT / "tests" / "goldens"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline_runner import build_machine_facts
from reader_runner import DEFAULT_MODES, normalize_base_url, parse_fallback_models, parse_json_loose, parse_token_payload, resolve_bearer_token


class MockReaderHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    response_body = (FIXTURES / "mock_reader_response.json").read_text(encoding="utf-8").encode("utf-8")

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/v1/responses":
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b'{"error":"not supported"}')))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(b'{"error":"not supported"}')
            return

        if self.path == "/v1/chat/completions":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(self.response_body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(self.response_body)
            return

        self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b'{"error":"unknown path"}')))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(b'{"error":"unknown path"}')

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return


def test_reader_smoke_with_mock_server(tmp_path: Path) -> None:
    golden = json.loads((GOLDENS / "reader_expected_markers.json").read_text(encoding="utf-8"))
    out_dir = tmp_path / "reader-smoke"

    server = ThreadingHTTPServer(("127.0.0.1", 0), MockReaderHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        proc = subprocess.run(  # noqa: S603
            [
                sys.executable,
                str(PROJECT_ROOT / "reader_runner.py"),
                "--payload",
                str(FIXTURES / "reader_payload_fixture.md"),
                "--prompt",
                str(PROJECT_ROOT / "prompts" / "reader_prompt.md"),
                "--mode",
                "summary",
                "--out",
                str(out_dir),
                "--base-url",
                f"http://http://127.0.0.1:{server.server_port}",
                "--api-key",
                "test-key",
                "--model",
                "mock-reader-model",
            ],
            cwd=PROJECT_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
    finally:
        server.shutdown()
        server.server_close()

    assert proc.returncode == 0, proc.stdout + proc.stderr

    summary = json.loads(proc.stdout)
    text = (out_dir / "reading_summary.md").read_text(encoding="utf-8")
    meta = json.loads((out_dir / "reading_summary.meta.json").read_text(encoding="utf-8"))

    for fragment in golden["required_text_fragments"]:
        assert fragment in text

    assert meta["api_kind"] == golden["expected_api_kind"]
    assert summary["base_url_policy"]
    assert summary["outputs"]["summary"]["endpoint"].endswith("/v1/chat/completions")


def test_reader_all_mode_updates_state_file(tmp_path: Path) -> None:
    out_dir = tmp_path / "reader-all"
    state_path = tmp_path / "reading_state.json"
    state_path.write_text(
        json.dumps(
            {
                "reading_id": "mock-reading",
                "created_at": "2026-03-12T00:00:00+08:00",
                "input_hash": "abc",
                "status": "computed",
                "time_confidence": "exact",
                "current_mode": "summary",
                "completed_modes": [],
                "notes": {"user_questions": [], "assumptions": [], "warnings": []},
                "artifacts": {},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    server = ThreadingHTTPServer(("127.0.0.1", 0), MockReaderHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        proc = subprocess.run(  # noqa: S603
            [
                sys.executable,
                str(PROJECT_ROOT / "reader_runner.py"),
                "--payload",
                str(FIXTURES / "reader_payload_fixture.md"),
                "--prompt",
                str(PROJECT_ROOT / "prompts" / "reader_prompt.md"),
                "--mode",
                "all",
                "--out",
                str(out_dir),
                "--state",
                str(state_path),
                "--base-url",
                f"http://127.0.0.1:{server.server_port}",
                "--api-key",
                "test-key",
                "--model",
                "mock-reader-model",
            ],
            cwd=PROJECT_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
    finally:
        server.shutdown()
        server.server_close()

    assert proc.returncode == 0, proc.stdout + proc.stderr

    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["status"] == "completed"
    assert state["completed_modes"] == DEFAULT_MODES
    assert state["current_mode"] == DEFAULT_MODES[-1]
    for mode in DEFAULT_MODES:
        assert (out_dir / f"reading_{mode}.md").exists()
        assert state["artifacts"][f"reading_{mode}"].endswith(f"reading_{mode}.md")
        assert state["artifacts"][f"reading_{mode}_meta"].endswith(f"reading_{mode}.meta.json")


def test_machine_facts_detect_nonempty_nested_reader_outputs(tmp_path: Path) -> None:
    out_dir = tmp_path / "reader-artifacts"
    reading_dir = out_dir / "reading"
    reading_dir.mkdir(parents=True, exist_ok=True)
    (reading_dir / "reading_summary.md").write_text("non-empty summary\n", encoding="utf-8")

    facts = build_machine_facts(out_dir)

    assert facts["READER_OUTPUT_NONEMPTY"] is True


def test_parse_json_loose_prefers_completion_payload() -> None:
    raw = (
        '{"error":{"message":"temporary"}}'
        '{"choices":[{"message":{"content":"final answer"}}],"model":"mock-reader-model"}'
    )
    payload = parse_json_loose(raw)
    assert payload["model"] == "mock-reader-model"
    assert payload["choices"][0]["message"]["content"] == "final answer"


def test_normalize_base_url_strips_duplicate_scheme_and_v1_suffix() -> None:
    assert normalize_base_url("https://https://api.openai.com/v1") == "https://api.openai.com"


def test_parse_token_payload_reads_nested_json_paths() -> None:
    raw = json.dumps({"tokens": {"access_token": "nested-token"}})
    assert parse_token_payload(raw, ["tokens.access_token"]) == "nested-token"


def test_resolve_bearer_token_prefers_file_then_command(tmp_path: Path) -> None:
    token_file = tmp_path / "token.json"
    token_file.write_text(json.dumps({"tokens": {"access_token": "file-token"}}), encoding="utf-8")

    token = resolve_bearer_token(
        inline_token="",
        token_file=str(token_file),
        token_command="python3 -c \"print('cmd-token')\"",
        token_json_paths=["tokens.access_token"],
    )
    assert token == "file-token"

    token = resolve_bearer_token(
        inline_token="",
        token_file="",
        token_command="python3 -c \"print('{\\\"token\\\": \\\"cmd-json-token\\\"}')\"",
        token_json_paths=["token"],
    )
    assert token == "cmd-json-token"


def test_parse_fallback_models_adds_gemini_defaults() -> None:
    models = parse_fallback_models(["gemini-3-flash-preview"], None)
    assert models[:3] == ["gemini-3-flash-preview", "gemini-2.5-flash", "gemini-2.0-flash"]
