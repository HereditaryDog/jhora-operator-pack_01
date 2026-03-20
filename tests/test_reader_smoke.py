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
from report_assembler import build_final_report_from_reading_dir, modes_for_requested_run, normalize_mode_output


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
    expected_modes = modes_for_requested_run(
        requested_mode="all",
        payload_text=(FIXTURES / "reader_payload_fixture.md").read_text(encoding="utf-8"),
    )
    assert state["completed_modes"] == expected_modes
    assert state["current_mode"] == expected_modes[-1]
    for mode in expected_modes:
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


def test_parse_json_loose_skips_non_json_noise_between_objects() -> None:
    raw = (
        "upstream warning\n"
        '{"error":{"message":"temporary"}}\n'
        "non-json trailer\n"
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


def test_parse_fallback_models_keeps_gemini_31_family_fixed() -> None:
    models = parse_fallback_models(["gemini-3.1-pro-preview"], None)
    assert models[:2] == ["gemini-3.1-pro-preview", "gemini-3.1-flash-lite-preview"]


def test_parse_fallback_models_strict_model_disables_default_fallbacks() -> None:
    models = parse_fallback_models(["gemini-3.1-pro-preview"], None, strict_model=True)
    assert models == ["gemini-3.1-pro-preview"]


def test_reader_prompt_contains_data_first_reasoning_contract() -> None:
    prompt = (PROJECT_ROOT / "prompts" / "reader_prompt.md").read_text(encoding="utf-8")
    assert "先列数据，再给结论" in prompt
    assert "因为 [星体/宫位/星座] 的结合，所以 [结论]" in prompt
    assert "[星体名称] ([英文]): [落入星座] [度数(如果有)] ([状态])，落入第[X]宫。" in prompt
    assert "每段大运分析前，必须先列出大运星体的本命位置" in prompt
    assert "CURRENT_DASHA_LOCK" in prompt
    assert "同一条具体星象配置" in prompt
    assert "全文中只允许完整展开 1 次" in prompt
    assert "附录是索引，不是正文备份" in prompt


def test_modes_for_requested_run_skips_follow_up_without_user_questions() -> None:
    payload = (FIXTURES / "reader_payload_fixture.md").read_text(encoding="utf-8")
    assert modes_for_requested_run(requested_mode="all", payload_text=payload) == ["summary", "volume_1", "volume_2", "volume_3"]


def test_modes_for_requested_run_keeps_follow_up_when_questions_exist() -> None:
    payload = "MODE: summary\n\nUSER_QUESTIONS:\n- 请重点解释感情关系\n"
    assert modes_for_requested_run(requested_mode="all", payload_text=payload) == ["summary", "volume_1", "volume_2", "volume_3", "follow_up"]


def test_normalize_mode_output_removes_repeated_preface_and_transitions() -> None:
    summary_text = "# 总序：命局定调与开卷判断\n\n总序正文\n\n## 卷一：本命架构与灵魂蓝图\n\n卷一正文\n"
    volume_1_text = "# 总序：命局定调与开卷判断\n\n重复前言\n\n# 卷一：本命架构与灵魂蓝图\n\n卷一正文\n\n**后续卷宗将自动继续生成。**\n"
    assert normalize_mode_output(summary_text, mode="summary") == "# 总序：命局定调与开卷判断\n\n总序正文"
    assert normalize_mode_output(volume_1_text, mode="volume_1") == "# 卷一：本命架构与灵魂蓝图\n\n卷一正文"


def test_normalize_mode_output_strips_auto_generation_process_paragraphs() -> None:
    summary_text = (
        "# 总序：命局定调与开卷判断\n\n"
        "这是正式总序。\n\n"
        "由于内容极其庞大，系统将以卷宗为单位为你自动生成。\n\n"
        "在即将自动生成的《卷一：本命架构与灵魂蓝图》中，我会先展开未来三年趋势。\n\n"
        "后续的卷宗中，我们将继续分析财富与关系。\n"
    )
    assert normalize_mode_output(summary_text, mode="summary") == "# 总序：命局定调与开卷判断\n\n这是正式总序。"


def test_normalize_mode_output_strips_unavailable_divisional_note() -> None:
    volume_3_text = (
        "# 卷三：事业、财富、关系与时运推演\n\n"
        "正文第一段。\n\n"
        "*(注：D20 Vimsamsa, D24 Chaturvimsamsa, D27 Bhamsa 在本次计算中不可用。)*\n\n"
        "正文第二段。\n"
    )
    assert normalize_mode_output(volume_3_text, mode="volume_3") == "# 卷三：事业、财富、关系与时运推演\n\n正文第一段。\n\n正文第二段。"


def test_build_final_report_from_reading_dir_creates_logical_single_report(tmp_path: Path) -> None:
    reading_dir = tmp_path / "reading"
    reading_dir.mkdir()
    (tmp_path / "request_context.json").write_text(
        json.dumps(
            {
                "request_id": "req_cover_test",
                "name": "测试用户",
                "gender": "女",
                "birth_date": "1996-04-01",
                "birth_time": "19:00:00",
                "timezone": 8.0,
                "location_name": "南京",
                "created_at": "2026-03-19T13:40:24+08:00",
                "report_language": "zh-CN",
                "requested_priority": "完整分析",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "pipeline_input.json").write_text(
        json.dumps(
            {
                "name": "测试用户",
                "birth": {
                    "date": "1996-04-01",
                    "time": "19:00:00",
                    "timezone": 8.0,
                    "location": {"name": "南京", "lat": 32.06, "lon": 118.79},
                },
                "meta": {"report_language": "zh-CN", "interaction_language": "zh-CN"},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (reading_dir / "reading_summary.md").write_text(
        "# 总序：命局定调与开卷判断\n\n总序正文\n\n## 卷二：核心能量枢纽（预告）\n\n预告内容\n",
        encoding="utf-8",
    )
    (reading_dir / "reading_volume_1.md").write_text(
        "# 总序：命局定调与开卷判断\n\n重复总序\n\n# 卷一：本命架构与灵魂蓝图\n\n卷一正文\n\n后续卷宗正在继续生成。\n",
        encoding="utf-8",
    )
    (reading_dir / "reading_volume_2.md").write_text("# 卷二：核心能量枢纽\n\n卷二正文\n", encoding="utf-8")
    (reading_dir / "reading_volume_3.md").write_text("# 卷三：事业、财富、关系与时运推演\n\n卷三正文\n", encoding="utf-8")
    (reading_dir / "reading_follow_up.md").write_text("# 补充卷：针对性追问答复\n\n不应并入主报告\n", encoding="utf-8")

    destination = tmp_path / "report_user_visible.md"
    build_final_report_from_reading_dir(reading_dir=reading_dir, destination_path=destination, include_follow_up=False)
    text = destination.read_text(encoding="utf-8")

    assert "# 报告封面" in text
    assert "- 姓名：测试用户" in text
    assert "- request_id：req_cover_test" in text
    assert "总序正文" in text
    assert "卷一正文" in text
    assert "卷二正文" in text
    assert "卷三正文" in text
    assert "预告内容" not in text
    assert "重复总序" not in text
    assert "不应并入主报告" not in text


def test_normalize_mode_output_removes_stock_boilerplate_and_usage_appendix() -> None:
    appendix_text = (
        "## 附录五：如何使用这份完整卷宗\n\n"
        "- 使用建议一：先看卷一。\n\n"
        "分析：因为以上数据链已经明确成立，所以本段结论与行动建议严格基于该数据推导。\n\n"
        "真正保留的内容。\n"
    )
    assert normalize_mode_output(appendix_text, mode="appendix") == "真正保留的内容。"
