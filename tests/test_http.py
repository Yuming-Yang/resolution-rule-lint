from rrlint.http import Fetcher


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.slept = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def test_cache_avoids_repeat_requests(tmp_path):
    calls = []

    def transport(url):
        calls.append(url)
        return url.encode()

    fetcher = Fetcher(tmp_path, transport=transport, min_interval=0)
    assert fetcher.get("https://example.test/a") == b"https://example.test/a"
    assert fetcher.get("https://example.test/a") == b"https://example.test/a"
    assert calls == ["https://example.test/a"]
    assert fetcher.network_requests == 1
    assert fetcher.is_cached("https://example.test/a")


def test_requests_are_spaced(tmp_path):
    clock = FakeClock()
    fetcher = Fetcher(
        tmp_path, transport=lambda u: b"x", min_interval=2.0, clock=clock, sleep=clock.sleep
    )
    fetcher.get("https://example.test/1")
    clock.now += 0.5
    fetcher.get("https://example.test/2")
    fetcher.get("https://example.test/1")  # cached: no wait
    assert clock.slept == [1.5]
