from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from PIL import Image


DEFAULT_EPHEMERIS_DIR = Path.home() / "Downloads"
FILENAME_RANGE_RE = re.compile(r"(?i)^(?P<start>\d{4})_(?P<end>\d{4})\.pdf$")


@dataclass
class EphemerisReference:
    target_date: str
    pdf_path: str
    page_number: int
    page_image: str
    page_pdf: str
    row_snippet: str
    context_excerpt: str


def resolve_ephemeris_dir() -> Path:
    configured = os.getenv("TRANSIT_EPHEMERIS_DIR", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    return DEFAULT_EPHEMERIS_DIR.resolve()


def discover_ephemeris_catalog(ephemeris_dir: Path) -> list[dict[str, Any]]:
    catalog: list[dict[str, Any]] = []
    if not ephemeris_dir.exists():
        return catalog
    for path in sorted(ephemeris_dir.iterdir()):
        if not path.is_file():
            continue
        match = FILENAME_RANGE_RE.match(path.name)
        if not match:
            continue
        catalog.append(
            {
                "path": path,
                "start_year": int(match.group("start")),
                "end_year": int(match.group("end")),
            }
        )
    return catalog


def add_years(base: date, years: int) -> date:
    try:
        return base.replace(year=base.year + years)
    except ValueError:
        return base.replace(month=2, day=28, year=base.year + years)


def select_ephemeris_target_dates(*, as_of_date: str, question_text: str) -> list[str]:
    base = date.fromisoformat(as_of_date)
    targets = [base]
    lowered = question_text.lower()
    wants_future = any(
        token in question_text for token in ("未来三年", "未来3年", "未来 3 年", "流年", "未来趋势")
    ) or any(token in lowered for token in ("future 3 years", "transit", "trend"))
    if wants_future or True:
        for years in (1, 2, 3):
            targets.append(add_years(base, years))
    seen: set[str] = set()
    out: list[str] = []
    for target in targets:
        iso = target.isoformat()
        if iso not in seen:
            out.append(iso)
            seen.add(iso)
    return out


def pick_catalog_entry_for_year(catalog: list[dict[str, Any]], year: int) -> dict[str, Any] | None:
    for entry in catalog:
        if entry["start_year"] <= year <= entry["end_year"]:
            return entry
    return None


def pdf_date_token(date_iso: str) -> str:
    year, month, day = date_iso.split("-")
    return f"{day}-{month}-{year[2:]}"


def _load_pypdf() -> tuple[Any, Any]:
    try:
        from pypdf import PdfReader, PdfWriter  # type: ignore

        return PdfReader, PdfWriter
    except ModuleNotFoundError:
        return None, None


def _helper_python() -> str:
    return os.getenv("TRANSIT_EPHEMERIS_PYTHON", "python3")


def _run_pypdf_helper(script: str, *args: str) -> dict[str, Any]:
    proc = subprocess.run(  # noqa: S603
        [_helper_python(), "-c", script, *args],
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"pypdf_helper_failed:{proc.stderr.strip()[:300]}")
    import json

    return json.loads(proc.stdout)


def find_date_page(pdf_path: Path, target_date: str) -> tuple[int | None, str, str]:
    token = pdf_date_token(target_date)
    PdfReader, _ = _load_pypdf()
    if PdfReader is not None:
        reader = PdfReader(str(pdf_path))
        for index, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            if token not in text:
                continue
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            for line_index, line in enumerate(lines):
                if token not in line:
                    continue
                context = lines[max(0, line_index - 2) : line_index + 3]
                return index + 1, line, "\n".join(context)
        return None, "", ""

    payload = _run_pypdf_helper(
        (
            "import json, sys\n"
            "from pathlib import Path\n"
            "from pypdf import PdfReader\n"
            "pdf_path = Path(sys.argv[1])\n"
            "token = sys.argv[2]\n"
            "reader = PdfReader(str(pdf_path))\n"
            "result = {'page_number': None, 'row_snippet': '', 'context_excerpt': ''}\n"
            "for index, page in enumerate(reader.pages):\n"
            "    text = page.extract_text() or ''\n"
            "    if token not in text:\n"
            "        continue\n"
            "    lines = [line.strip() for line in text.splitlines() if line.strip()]\n"
            "    for line_index, line in enumerate(lines):\n"
            "        if token not in line:\n"
            "            continue\n"
            "        context = lines[max(0, line_index - 2): line_index + 3]\n"
            "        result = {'page_number': index + 1, 'row_snippet': line, 'context_excerpt': '\\n'.join(context)}\n"
            "        break\n"
            "    if result['page_number'] is not None:\n"
            "        break\n"
            "print(json.dumps(result, ensure_ascii=False))\n"
        ),
        str(pdf_path),
        token,
    )
    return payload.get("page_number"), payload.get("row_snippet", ""), payload.get("context_excerpt", "")


def render_page_assets(pdf_path: Path, page_number: int, out_dir: Path, stem: str) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    single_page_pdf = out_dir / f"{stem}_page_{page_number:03d}.pdf"
    page_image = out_dir / f"{stem}_page_{page_number:03d}.jpg"

    PdfReader, PdfWriter = _load_pypdf()
    if PdfReader is not None and PdfWriter is not None:
        reader = PdfReader(str(pdf_path))
        writer = PdfWriter()
        writer.add_page(reader.pages[page_number - 1])
        with single_page_pdf.open("wb") as handle:
            writer.write(handle)
    else:
        _run_pypdf_helper(
            (
                "import json, sys\n"
                "from pathlib import Path\n"
                "from pypdf import PdfReader, PdfWriter\n"
                "pdf_path = Path(sys.argv[1])\n"
                "page_number = int(sys.argv[2])\n"
                "out_path = Path(sys.argv[3])\n"
                "reader = PdfReader(str(pdf_path))\n"
                "writer = PdfWriter()\n"
                "writer.add_page(reader.pages[page_number - 1])\n"
                "with out_path.open('wb') as handle:\n"
                "    writer.write(handle)\n"
                "print(json.dumps({'ok': True}, ensure_ascii=False))\n"
            ),
            str(pdf_path),
            str(page_number),
            str(single_page_pdf),
        )

    if shutil.which("sips"):
        proc = subprocess.run(  # noqa: S603
            [
                "sips",
                "-s",
                "format",
                "jpeg",
                str(single_page_pdf),
                "--out",
                str(page_image),
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0 or not page_image.exists():
            raise RuntimeError(f"sips_failed:{proc.stderr.strip()[:300]}")
    elif shutil.which("pdftoppm"):
        out_prefix = page_image.with_suffix("")
        proc = subprocess.run(  # noqa: S603
            [
                "pdftoppm",
                "-jpeg",
                "-singlefile",
                str(single_page_pdf),
                str(out_prefix),
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0 or not page_image.exists():
            raise RuntimeError(f"pdftoppm_failed:{proc.stderr.strip()[:300]}")
    else:
        raise RuntimeError("missing_pdf_rasterizer: install macOS sips or Linux poppler-utils (pdftoppm)")

    with Image.open(page_image) as image:
        rotated = image.rotate(90, expand=True)
        rotated.save(page_image, quality=88)

    return single_page_pdf, page_image


def build_transit_ephemeris_bundle(*, as_of_date: str, question_text: str, out_dir: Path) -> dict[str, Any]:
    ephemeris_dir = resolve_ephemeris_dir()
    catalog = discover_ephemeris_catalog(ephemeris_dir)
    target_dates = select_ephemeris_target_dates(as_of_date=as_of_date, question_text=question_text)

    references: list[EphemerisReference] = []
    missing_dates: list[str] = []

    for target_date in target_dates:
        entry = pick_catalog_entry_for_year(catalog, int(target_date[:4]))
        if not entry:
            missing_dates.append(target_date)
            continue
        pdf_path = Path(entry["path"])
        page_number, row_snippet, context_excerpt = find_date_page(pdf_path, target_date)
        if not page_number:
            missing_dates.append(target_date)
            continue
        stem = target_date.replace("-", "_")
        page_pdf, page_image = render_page_assets(pdf_path, page_number, out_dir, stem)
        references.append(
            EphemerisReference(
                target_date=target_date,
                pdf_path=str(pdf_path),
                page_number=page_number,
                page_image=str(page_image),
                page_pdf=str(page_pdf),
                row_snippet=row_snippet,
                context_excerpt=context_excerpt,
            )
        )

    status = "available"
    if not references:
        status = "missing"
    elif missing_dates:
        status = "partial"

    return {
        "status": status,
        "ephemeris_dir": str(ephemeris_dir),
        "target_dates": target_dates,
        "missing_dates": missing_dates,
        "references": [asdict(reference) for reference in references],
    }
