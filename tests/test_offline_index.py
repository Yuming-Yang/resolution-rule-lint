"""`rrlint corpus index` fails cleanly when the CFTC listing cannot be reached."""

import http.client
import io
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from rrlint.cli import main
from rrlint.http import Fetcher, FetchError

FIXTURES = Path(__file__).parent / "fixtures"


def refuse(request, *args, **kwargs):
    raise urllib.error.URLError("[Errno -3] Temporary failure in name resolution")


def index_args(tmp_path, *extra):
    data, cache = tmp_path / "data", tmp_path / "cache"
    return [
        "corpus",
        "index",
        "--data",
        str(data),
        "--cache",
        str(cache),
        "--interval",
        "0",
        *extra,
    ]


def files(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.URLError("[Errno -3] Temporary failure in name resolution"),
        ConnectionRefusedError(111, "Connection refused"),
        TimeoutError("timed out"),
        http.client.BadStatusLine("garbage"),
        http.client.IncompleteRead(b"half a page", 100),
    ],
    ids=["urlerror", "refused", "timeout", "not http", "cut short"],
)
def test_fetcher_wraps_network_errors(tmp_path, error):
    def transport(url):
        raise error

    fetcher = Fetcher(tmp_path, transport=transport, min_interval=0)
    with pytest.raises(FetchError) as caught:
        fetcher.get("https://example.test/a")
    assert caught.value.url == "https://example.test/a"
    assert str(caught.value) == str(error)
    assert caught.value.__cause__ is error
    assert fetcher.network_requests == 0
    assert files(tmp_path) == []


def test_fetcher_does_not_wrap_other_errors(tmp_path):
    def transport(url):
        raise KeyError("a bug in the transport")

    with pytest.raises(KeyError):
        Fetcher(tmp_path, transport=transport, min_interval=0).get("https://example.test/a")


def test_fetcher_does_not_wrap_cache_write_errors(tmp_path):
    """A full or read-only disk is not a network failure."""
    (tmp_path / "http").write_text("a file where the cache directory should be")
    fetcher = Fetcher(tmp_path, transport=lambda url: b"x", min_interval=0)
    with pytest.raises(OSError) as caught:
        fetcher.get("https://example.test/a")
    assert not isinstance(caught.value, FetchError)


def test_corpus_index_offline_exits_1_and_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    assert main(index_args(tmp_path)) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith(
        "error: could not read the CFTC KEX products listing at https://"
    )
    assert "Temporary failure in name resolution" in captured.err
    assert "needs network access" in captured.err
    assert "Traceback" not in captured.err
    assert captured.err.count("\n") == 1
    assert files(tmp_path) == []


def test_corpus_index_writes_no_index_when_a_later_listing_fails(tmp_path, monkeypatch, capsys):
    """KEX answers, QCEX does not: the KEX index is not written either."""
    listing = (FIXTURES / "listing_products.html").read_bytes()

    def kex_only(request, *args, **kwargs):
        if "Organization=KEX" not in request.full_url:
            raise urllib.error.URLError("no route to host")
        return io.BytesIO(listing)

    monkeypatch.setattr(urllib.request, "urlopen", kex_only)
    data = tmp_path / "data"
    (data / "index").mkdir(parents=True)
    existing = data / "index" / "kex-products.jsonl"
    existing.write_text('{"kept": true}\n')
    assert main(index_args(tmp_path, "--kind", "products")) == 1
    err = capsys.readouterr().err
    assert "error: could not read the CFTC QCEX products listing" in err
    assert "no index file was written" in err
    assert "Traceback" not in err
    assert files(data) == ["index/kex-products.jsonl"]
    assert existing.read_text() == '{"kept": true}\n'


def test_corpus_index_still_writes_when_the_network_answers(tmp_path, monkeypatch, capsys):
    listing = (FIXTURES / "listing_products.html").read_bytes()
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, **kwargs: io.BytesIO(listing))
    assert main(index_args(tmp_path, "--org", "KEX", "--kind", "products")) == 0
    assert files(tmp_path / "data") == ["index/kex-products.jsonl"]
    assert (tmp_path / "data/index/kex-products.jsonl").read_text().strip()
    assert "error" not in capsys.readouterr().err


def test_corpus_index_entry_point_exits_1_without_a_traceback(tmp_path):
    """A separate process, with the network made unreachable through a dead local proxy."""
    run = subprocess.run(
        [
            *(sys.executable, "-c", "import sys; from rrlint.cli import main; sys.exit(main())"),
            *index_args(tmp_path),
        ],
        env={"https_proxy": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"},
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert run.returncode == 1
    assert run.stderr.startswith("error: could not read the CFTC KEX products listing")
    assert "Traceback" not in run.stderr
    assert run.stdout == ""
    assert files(tmp_path) == []


def test_corpus_index_reports_a_reply_that_is_not_http(tmp_path, monkeypatch, capsys):
    def garbage(request, *args, **kwargs):
        raise http.client.BadStatusLine("garbage")

    monkeypatch.setattr(urllib.request, "urlopen", garbage)
    assert main(index_args(tmp_path)) == 1
    err = capsys.readouterr().err
    assert err.startswith("error: could not read the CFTC KEX products listing")
    assert "garbage" in err and "Traceback" not in err
    assert files(tmp_path) == []
