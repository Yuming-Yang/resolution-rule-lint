"""Commands that read filings fail cleanly when a PDF in the cache is damaged."""

import json
import shutil
import subprocess
import sys
import urllib.request
import zlib
from pathlib import Path

import pytest
from pypdf.errors import LimitReachedError, ParseError
from test_missing_cache import COMMANDS, commands

from rrlint import pdf
from rrlint.cli import main
from rrlint.corpus import UnreadablePdfError, cached_text
from rrlint.http import Fetcher

ROOT = Path(__file__).parent.parent
URL = "https://example.test/filing.pdf"
SENTENCE = "The contract resolves to Yes if the value is above 3 percent."


def synthetic_pdf(pages: int = 3) -> bytes:
    """A small valid PDF with one line of text and a few rules per page."""
    objects = [b"", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for n in range(pages):
        content = f"BT /F1 12 Tf 72 720 Td (Page {n + 1}. {SENTENCE}) Tj ET\n".encode()
        content += b"0 0 0 RG 72 700 m 300 700 l S\n" * 20
        stream = zlib.compress(content)
        head = f"<< /Length {len(stream)} /Filter /FlateDecode >>\nstream\n".encode()
        objects.append(head + stream + b"\nendstream")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objects)} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>".encode()
        )
        kids.append(f"{len(objects)} 0 R")
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Count {pages} /Kids [{' '.join(kids)}] >>".encode()
    out, offsets = b"%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n".encode()
    return out + b"%%EOF\n"


GOOD = synthetic_pdf()
DAMAGED = {
    "empty": b"",
    "truncated": GOOD[: len(GOOD) // 2],
    "cut short": GOOD[: len(GOOD) // 4],
    "missing trailer": GOOD[:-60],
    "header only": b"%PDF-1.4\n",
    "html error page": b"<html><body>503 Service Unavailable</body></html>",
    "binary noise": b"\x00\x01not a pdf" * 50,
}


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("tests must not use the network")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)


def files(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


def documents():
    lines = (ROOT / "data/documents.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


def damaged_cache(cache: Path, body: bytes, terms_text: str | None = None) -> Fetcher:
    """A cache holding every recorded document, each with the same damaged body.

    With ``terms_text``, terms documents also have their extracted text, so a
    command gets as far as reading a redline PDF.
    """
    fetcher = Fetcher(cache)
    for d in documents():
        path = fetcher.path_for(d["url"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        if terms_text is not None and d["role"] == "terms":
            path.with_suffix(".txt").write_text(terms_text)
    return fetcher


def assert_clean_failure(status, captured, cache):
    assert status == 1
    assert captured.out == ""
    assert captured.err.startswith(f"error: {cache.resolve() / 'http'}")
    assert "is not a readable PDF" in captured.err
    assert "delete it and run `rrlint corpus fetch --recorded`" in captured.err
    assert "Traceback" not in captured.err
    assert captured.err.count("\n") == 1
    named = Path(captured.err.removeprefix("error: ").split(" is not a readable PDF")[0])
    assert named.is_file()


def test_synthetic_pdf_is_read_by_both_readers(tmp_path):
    path = tmp_path / "good.pdf"
    path.write_bytes(GOOD)
    assert pdf.pdf_text(path).count(SENTENCE) == 3
    old, new = pdf.versions(pdf.redline(path))
    assert old == new and new.count(SENTENCE) == 3


@pytest.mark.parametrize("kind", DAMAGED)
@pytest.mark.parametrize("read", [pdf.pdf_text, pdf.redline], ids=["pdf_text", "redline"])
def test_damaged_pdf_raises_unreadable_pdf_error(kind, read, tmp_path):
    path = tmp_path / "damaged.pdf"
    path.write_bytes(DAMAGED[kind])
    with pytest.raises(UnreadablePdfError) as caught:
        read(path)
    assert caught.value.path == path
    assert str(caught.value).startswith(f"{path} is not a readable PDF (")
    assert "\n" not in str(caught.value)
    assert caught.value.__cause__ is not None


@pytest.mark.parametrize("error", [LimitReachedError("too many objects"), ParseError("bad token")])
def test_any_pypdf_parse_error_is_reported_as_unreadable(error, tmp_path, monkeypatch):
    def reject(path):
        raise error

    monkeypatch.setattr(pdf, "PdfReader", reject)
    with pytest.raises(UnreadablePdfError) as caught:
        pdf.pdf_text(tmp_path / "damaged.pdf")
    assert caught.value.__cause__ is error


def test_cached_text_leaves_no_text_file_for_a_damaged_pdf(tmp_path, no_network):
    fetcher = Fetcher(tmp_path)
    path = fetcher.path_for(URL)
    path.parent.mkdir(parents=True)
    path.write_bytes(DAMAGED["truncated"])
    with pytest.raises(UnreadablePdfError):
        cached_text(fetcher, URL)
    assert files(tmp_path) == [str(path.relative_to(tmp_path))]


@pytest.mark.parametrize("error", [KeyError("bug"), ValueError("bug"), OSError("disk")])
def test_other_errors_while_reading_a_pdf_are_not_caught(error, tmp_path, monkeypatch, capsys):
    """Only the PDF libraries' own parse errors are reported as a damaged file."""

    def broken(path):
        raise error

    path = tmp_path / "good.pdf"
    path.write_bytes(GOOD)
    monkeypatch.setattr(pdf, "PdfReader", broken)
    monkeypatch.setattr(pdf.pdfplumber, "open", broken)
    for read in (pdf.pdf_text, pdf.redline):
        with pytest.raises(type(error)) as caught:
            read(path)
        assert caught.value is error
    with pytest.raises(type(error)):
        main(["text", str(path)])


@pytest.mark.parametrize("name", COMMANDS)
def test_command_reports_damaged_cached_pdf_and_exits_1(
    name, tmp_path, no_network, capsys, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    cache = tmp_path / "cache"
    damaged_cache(cache, DAMAGED["truncated"])
    before = files(tmp_path)
    status = main([*commands(tmp_path)[name], "--cache", str(cache)])
    assert_clean_failure(status, capsys.readouterr(), cache)
    assert files(tmp_path) == before


@pytest.mark.parametrize("kind", DAMAGED)
def test_check_reports_each_kind_of_damage(kind, tmp_path, no_network, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cache = tmp_path / "cache"
    damaged_cache(cache, DAMAGED[kind])
    status = main([*commands(tmp_path)["check"], "--cache", str(cache)])
    assert_clean_failure(status, capsys.readouterr(), cache)


@pytest.mark.parametrize("name", ["corpus redlines", "report"])
def test_command_reports_damaged_redline_pdf_and_exits_1(
    name, tmp_path, no_network, capsys, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    cache = tmp_path / "cache"
    damaged_cache(cache, DAMAGED["truncated"], terms_text=SENTENCE * 5)
    before = files(tmp_path)
    status = main([*commands(tmp_path)[name], "--cache", str(cache)])
    captured = capsys.readouterr()
    assert_clean_failure(status, captured, cache)
    redlines = {
        str(Fetcher(cache).path_for(d["url"]).resolve())
        for d in documents()
        if d["role"] == "redline"
    }
    assert captured.err.removeprefix("error: ").split(" is not a readable PDF")[0] in redlines
    assert files(tmp_path) == before


def test_corpus_extract_reports_damaged_pdf_and_leaves_data_alone(tmp_path, no_network, capsys):
    data, cache = tmp_path / "data", tmp_path / "cache"
    data.mkdir()
    shutil.copy(ROOT / "data/documents.jsonl", data / "documents.jsonl")
    damaged_cache(cache, DAMAGED["truncated"])
    before = files(tmp_path)
    status = main(["corpus", "extract", "--data", str(data), "--cache", str(cache)])
    assert_clean_failure(status, capsys.readouterr(), cache)
    assert files(tmp_path) == before
    assert files(data) == ["documents.jsonl"]


@pytest.mark.parametrize("command", [["text"], ["check"], ["check", "--json"]])
def test_damaged_pdf_outside_the_cache_gets_no_fetch_advice(command, tmp_path, no_network, capsys):
    path = tmp_path / "mine.pdf"
    path.write_bytes(DAMAGED["truncated"])
    assert main([*command, str(path), "--cache", str(tmp_path / "cache")]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith(f"error: {path} is not a readable PDF (")
    assert "corpus fetch" not in captured.err
    assert "Traceback" not in captured.err
    assert captured.err.count("\n") == 1


def test_diff_reports_a_damaged_pdf(tmp_path, no_network, capsys):
    good, bad = tmp_path / "good.pdf", tmp_path / "bad.pdf"
    good.write_bytes(GOOD)
    bad.write_bytes(DAMAGED["empty"])
    assert main(["diff", str(good), str(bad)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith(f"error: {bad} is not a readable PDF (")


def test_entry_point_exits_1_without_a_traceback(tmp_path):
    """A separate process, with the network made unreachable through a dead local proxy."""
    data, cache = tmp_path / "data", tmp_path / "cache"
    data.mkdir()
    shutil.copy(ROOT / "data/documents.jsonl", data / "documents.jsonl")
    damaged_cache(cache, DAMAGED["truncated"])
    before = files(tmp_path)
    run = subprocess.run(
        [
            *(sys.executable, "-c", "import sys; from rrlint.cli import main; sys.exit(main())"),
            *("corpus", "extract", "--data", str(data), "--cache", str(cache)),
        ],
        env={"https_proxy": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"},
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert run.returncode == 1
    assert run.stderr.startswith(f"error: {cache / 'http'}")
    assert "is not a readable PDF" in run.stderr
    assert "rrlint corpus fetch --recorded" in run.stderr
    assert "Traceback" not in run.stderr
    assert run.stderr.count("\n") == 1
    assert run.stdout == ""
    assert files(tmp_path) == before
