"""A download that gets cut off must never be saved as a finished file."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from scripts.download_flights import download

CONTENT = b"flight data" * 1000


@pytest.fixture
def site():
    class Site(BaseHTTPRequestHandler):
        cut_off = 0
        requests = 0

        def do_GET(self):
            Site.requests += 1
            self.send_response(200)
            self.send_header("Content-Length", str(len(CONTENT)))
            self.end_headers()
            self.wfile.write(CONTENT[:500] if Site.requests <= Site.cut_off else CONTENT)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Site.url = f"http://127.0.0.1:{server.server_port}/file.zip"
    yield Site
    server.shutdown()
    server.server_close()


def test_whole_file_is_saved(site, tmp_path):
    download(site.url, tmp_path / "file.zip")
    assert (tmp_path / "file.zip").read_bytes() == CONTENT
    assert site.requests == 1


def test_cut_off_download_is_tried_again(site, tmp_path):
    site.cut_off = 1
    download(site.url, tmp_path / "file.zip")
    assert (tmp_path / "file.zip").read_bytes() == CONTENT
    assert site.requests == 2


def test_download_that_keeps_failing_leaves_no_file(site, tmp_path):
    site.cut_off = 3
    with pytest.raises(SystemExit):
        download(site.url, tmp_path / "file.zip")
    assert list(tmp_path.iterdir()) == []
