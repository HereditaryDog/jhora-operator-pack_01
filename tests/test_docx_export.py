from __future__ import annotations

import sys
from pathlib import Path
from zipfile import ZipFile

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from docx_export import markdown_to_docx


def test_markdown_to_docx_writes_valid_package(tmp_path: Path) -> None:
    destination = tmp_path / "report_user_visible.docx"
    markdown_to_docx(
        "# 标题\n\n## 二级标题\n\n- 第一条\n- 第二条\n\n这是**正文**。",
        destination,
        title="测试报告",
    )

    assert destination.exists()
    with ZipFile(destination) as archive:
        names = set(archive.namelist())
        document_xml = archive.read("word/document.xml").decode("utf-8")
        core_xml = archive.read("docProps/core.xml").decode("utf-8")

    assert "[Content_Types].xml" in names
    assert "word/document.xml" in names
    assert "word/styles.xml" in names
    assert "docProps/core.xml" in names
    assert "标题" in document_xml
    assert "• 第一条" in document_xml
    assert "正文" in document_xml
    assert "测试报告" in core_xml
