# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — downloads that try again
"""Run a real download recipe with the real curl against a local TLS server that fails first.

The host of the file cannot be made to fail on request, so a server of this test answers in its place. The same recipe
meets the real host whenever the native tools are downloaded.
"""

from __future__ import annotations

import shutil
import ssl
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOST = "raw.githubusercontent.com"
TARGET = ".tool-cache/native-downloads/osv-scanner_2.8.1_LICENSE"
RETRIES = "--retry 5 --retry-max-time 240"


class _Server(ThreadingHTTPServer):
    """Hold the answers still to be given and count the requests."""

    answers: list[int]
    requests: int


class _Handler(BaseHTTPRequestHandler):
    """Give the next answer; the last one stays."""

    def do_GET(self) -> None:
        """Answer with the planned status, and with the real file when that is 200."""
        server = cast(_Server, self.server)
        server.requests += 1
        status = server.answers.pop(0) if len(server.answers) > 1 else server.answers[0]
        body = (ROOT / TARGET).read_bytes() if status == 200 else b"unavailable\n"
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="module")
def certificate(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Make a certificate for the host of the download, valid for one day and trusted by this test alone."""
    folder = tmp_path_factory.mktemp("certificate")
    subprocess.run(
        [
            *("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256"),
            *("-nodes", "-days", "1", "-subj", f"/CN={HOST}"),
            *("-addext", f"subjectAltName=DNS:{HOST}"),
            *("-keyout", str(folder / "key.pem"), "-out", str(folder / "certificate.pem")),
        ],
        check=True,
        capture_output=True,
        timeout=300,
    )
    return folder


@contextmanager
def _serve(certificate: Path, answers: list[int]) -> Iterator[_Server]:
    """Serve the planned answers over TLS on a free local port."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certificate / "certificate.pem", certificate / "key.pem")
    with _Server(("127.0.0.1", 0), _Handler) as server:
        server.answers, server.requests = answers, 0
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize(
    ("answers", "status", "requests"),
    [([503, 503, 200], 0, 3), ([503], 2, 6), ([404], 2, 1)],
    ids=["short failure", "lasting failure", "absent file"],
)
def test_the_recipe_outlasts_a_short_failure_and_no_other(
    tmp_path: Path, certificate: Path, answers: list[int], status: int, requests: int
) -> None:
    """Save the file after two failures; give up on a lasting failure and at once on an absent file."""
    shutil.copyfile(ROOT / "Makefile", tmp_path / "Makefile")
    with _serve(certificate, answers) as server:
        # The recipe keeps its own address: curl's settings file leads the host to the local server.
        (tmp_path / ".curlrc").write_text(
            f'connect-to = "{HOST}:443:127.0.0.1:{server.server_port}"\n'
            f'cacert = "{certificate / "certificate.pem"}"\n'
            "retry-delay = 1\n",
            encoding="utf-8",
        )
        result = subprocess.run(
            ["/usr/bin/make", TARGET],
            cwd=tmp_path,
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "CURL_HOME": str(tmp_path)},
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
    assert (result.returncode, server.requests) == (status, requests), result.stderr
    saved = {path.name: path.read_bytes() for path in (tmp_path / TARGET).parent.iterdir()}
    expected = {} if status else {Path(TARGET).name: (ROOT / TARGET).read_bytes()}
    assert saved == expected


@pytest.mark.parametrize(
    "name", ["Makefile", ".devcontainer/setup.sh", ".github/workflows/codeql.yml"]
)
def test_every_download_tries_again(name: str) -> None:
    """Hold each curl command of the recipes, the container setup and the analysis to the same limits."""
    text = (ROOT / name).read_text(encoding="utf-8").replace("\\\n", " ")
    commands = [line for line in text.splitlines() if "curl --" in line]
    assert commands
    assert [command for command in commands if RETRIES not in command] == []
