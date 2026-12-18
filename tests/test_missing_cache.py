"""Commands that read filings fail cleanly when the download cache is empty."""

import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from rrlint.cli import main
from rrlint.corpus import MissingCacheError, cached_pdf, cached_text, local_pdf
from rrlint.http import Fetcher

ROOT = Path(__file__).parent.parent
URL = "https://example.test/filing.pdf"


@pytest.fixture
def offline(monkeypatch):
    """Make every network request fail the way it does with no connection."""
    calls = []

    def refuse(request, *args, **kwargs):
        calls.append(request)
        raise urllib.error.URLError("[Errno -3] Temporary failure in name resolution")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    return calls


def unreachable(url):
    raise urllib.error.URLError("no route to host")


def test_cached_pdf_raises_missing_cache_error_when_download_fails(tmp_path):
    fetcher = Fetcher(tmp_path, transport=unreachable, min_interval=0)
    with pytest.raises(MissingCacheError) as caught:
        cached_pdf(fetcher, URL)
    message = str(caught.value)
    assert URL in message
    assert str(fetcher.cache_dir) in message
    assert "no route to host" in message
    assert "rrlint corpus fetch --recorded" in message


def test_cached_text_raises_missing_cache_error_when_download_fails(tmp_path):
    fetcher = Fetcher(tmp_path, transport=unreachable, min_interval=0)
    with pytest.raises(MissingCacheError):
        cached_text(fetcher, URL)


def test_cached_pdf_still_downloads_when_the_network_answers(tmp_path):
    fetcher = Fetcher(tmp_path, transport=lambda url: b"%PDF", min_interval=0)
    assert cached_pdf(fetcher, URL).read_bytes() == b"%PDF"
    assert fetcher.network_requests == 1


def test_cached_documents_are_read_without_a_request(tmp_path):
    Fetcher(tmp_path, transport=lambda url: b"%PDF", min_interval=0).get(URL)
    fetcher = Fetcher(tmp_path, transport=unreachable, min_interval=0)
    assert cached_pdf(fetcher, URL).read_bytes() == b"%PDF"
    assert local_pdf(fetcher, URL) == fetcher.path_for(URL)
    assert fetcher.network_requests == 0


def test_local_pdf_never_downloads(tmp_path):
    calls = []
    fetcher = Fetcher(tmp_path, transport=lambda url: calls.append(url) or b"x", min_interval=0)
    with pytest.raises(MissingCacheError) as caught:
        local_pdf(fetcher, URL)
    assert calls == []
    assert "rrlint corpus fetch --recorded" in str(caught.value)


def commands(tmp_path):
    data = ["--data", str(ROOT / "data")]
    gold = str(ROOT / "eval/gold/labels.jsonl")
    selection = str(ROOT / "eval/gold/selection.jsonl")
    out = str(tmp_path / "out.json")
    return {
        "corpus redlines": ["corpus", "redlines", *data, "--out", out],
        "eval extraction dev": [
            *("eval", "extraction", "--split", "dev"),
            *(*data, "--labels", gold, "--out", out),
        ],
        "eval extraction test": [
            *("eval", "extraction", "--split", "test"),
            *(*data, "--labels", gold, "--out", out),
        ],
        "eval extraction test reviewed": [
            *("eval", "extraction", "--split", "test", "--reviewed"),
            *(*data, "--labels", gold, "--out", out),
        ],
        "eval synthetic": ["eval", "synthetic", *data, "--selection", selection, "--out", out],
        "eval false-alarms": [
            *("eval", "false-alarms", *data, "--selection", selection, "--out", out),
            *("--sample-out", str(tmp_path / "sample.jsonl")),
        ],
        "eval pairs": [
            *("eval", "pairs", *data, "--out", out),
            *("--labels", str(ROOT / "eval/pairs/labels.jsonl")),
        ],
        "eval disputes": [
            *("eval", "disputes", *data, "--out", out),
            *("--cases", str(ROOT / "eval/disputes/cases.jsonl")),
        ],
        "report": ["report", *data, "--out", str(tmp_path / "docs")],
        "check": ["check", "KEX:56214", *data],
        "text": ["text", "KEX:56214", *data],
        "review sheet": [
            *("review", "sheet", *data, "--root", str(ROOT)),
            *("--out", str(tmp_path / "worksheet.html")),
        ],
    }


COMMANDS = list(commands(Path("unused")))


@pytest.mark.parametrize("name", COMMANDS)
def test_command_reports_missing_cache_and_exits_1(name, tmp_path, offline, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cache = tmp_path / "cache"
    status = main([*commands(tmp_path)[name], "--cache", str(cache)])
    captured = capsys.readouterr()
    assert status == 1
    assert captured.err.startswith("error: the local CFTC cache")
    assert "rrlint corpus fetch --recorded" in captured.err
    assert "Traceback" not in captured.err
    assert not list(tmp_path.glob("out.json")) and not (tmp_path / "docs").exists()


def test_corpus_extract_reports_missing_cache_and_leaves_data_alone(tmp_path, offline, capsys):
    data = tmp_path / "data"
    data.mkdir()
    shutil.copy(ROOT / "data/documents.jsonl", data / "documents.jsonl")
    status = main(["corpus", "extract", "--data", str(data), "--cache", str(tmp_path / "cache")])
    assert status == 1
    assert "rrlint corpus fetch --recorded" in capsys.readouterr().err
    assert [p.name for p in data.iterdir()] == ["documents.jsonl"]


def test_missing_cache_makes_one_request_then_stops(tmp_path, offline, capsys):
    status = main([*commands(tmp_path)["eval synthetic"], "--cache", str(tmp_path / "cache")])
    assert status == 1
    assert len(offline) == 1


def test_entry_point_exits_1_without_a_traceback(tmp_path):
    """A separate process, with the network made unreachable through a dead local proxy."""
    data = tmp_path / "data"
    data.mkdir()
    shutil.copy(ROOT / "data/documents.jsonl", data / "documents.jsonl")
    run = subprocess.run(
        [
            *(sys.executable, "-c", "import sys; from rrlint.cli import main; sys.exit(main())"),
            *("corpus", "extract", "--data", str(data), "--cache", str(tmp_path / "cache")),
        ],
        env={"https_proxy": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"},
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert run.returncode == 1
    assert run.stderr.startswith("error: the local CFTC cache")
    assert "rrlint corpus fetch --recorded" in run.stderr
    assert "Traceback" not in run.stderr
    assert run.stdout == ""
