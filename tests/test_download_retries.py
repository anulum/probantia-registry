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

import hashlib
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

from project_environment import DEFAULT, environment_executable

ROOT = Path(__file__).resolve().parents[1]
HOST = "raw.githubusercontent.com"
INDEX = "files.pythonhosted.org"
TARGET = ".tool-cache/native-downloads/osv-scanner_2.8.1_LICENSE"
RETRIES = "--retry 5 --retry-max-time 240"


class _Server(ThreadingHTTPServer):
    """Hold the answers still to be given and count the requests."""

    answers: list[int]
    requests: int
    file: bytes


class _Handler(BaseHTTPRequestHandler):
    """Give the next answer; the last one stays."""

    def do_GET(self) -> None:
        """Answer with the planned status, and with the real file when that is 200."""
        server = cast(_Server, self.server)
        server.requests += 1
        status = server.answers.pop(0) if len(server.answers) > 1 else server.answers[0]
        body = server.file if status == 200 else b"unavailable\n"
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="module")
def certificate(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Make a certificate for the two hosts, valid for one day and trusted by this test alone."""
    folder = tmp_path_factory.mktemp("certificate")
    subprocess.run(
        [
            *("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256"),
            *("-nodes", "-days", "1", "-subj", f"/CN={HOST}"),
            *("-addext", f"subjectAltName=DNS:{HOST},DNS:{INDEX}"),
            *("-keyout", str(folder / "key.pem"), "-out", str(folder / "certificate.pem")),
        ],
        check=True,
        capture_output=True,
        timeout=300,
    )
    return folder


@contextmanager
def _serve(certificate: Path, answers: list[int], file: bytes) -> Iterator[_Server]:
    """Serve the planned answers over TLS on a free local port."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certificate / "certificate.pem", certificate / "key.pem")
    with _Server(("127.0.0.1", 0), _Handler) as server:
        server.answers, server.requests, server.file = answers, 0, file
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def _make(root: Path, certificate: Path, server: _Server, target: str) -> tuple[int, str]:
    """Run a recipe that keeps its own address: curl's settings file leads the hosts to the server."""
    (root / ".curlrc").write_text(
        "".join(
            f'connect-to = "{host}:443:127.0.0.1:{server.server_port}"\n' for host in (HOST, INDEX)
        )
        + f'cacert = "{certificate / "certificate.pem"}"\nretry-delay = 1\n',
        encoding="utf-8",
    )
    result = subprocess.run(
        ["/usr/bin/make", target],
        cwd=root,
        env={"PATH": "/usr/bin:/bin", "HOME": str(root), "CURL_HOME": str(root)},
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    return result.returncode, result.stderr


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
    with _serve(certificate, answers, (ROOT / TARGET).read_bytes()) as server:
        returned, errors = _make(tmp_path, certificate, server, TARGET)
    assert (returned, server.requests) == (status, requests), errors
    saved = {path.name: path.read_bytes() for path in (tmp_path / TARGET).parent.iterdir()}
    expected = {} if status else {Path(TARGET).name: (ROOT / TARGET).read_bytes()}
    assert saved == expected


def test_the_pinned_wheels_are_fetched_once_and_compared(tmp_path: Path, certificate: Path) -> None:
    """Fetch the wheel of a needed package, keep it on the next run and refuse other bytes."""
    shutil.copyfile(ROOT / "Makefile", tmp_path / "Makefile")
    shutil.copytree(
        ROOT / "tools", tmp_path / "tools", ignore=shutil.ignore_patterns("__pycache__")
    )
    (tmp_path / DEFAULT).symlink_to((ROOT / environment_executable("python")).parent.parent)
    file, name = b"the bytes of a wheel", "example_needed-1.2-py3-none-any.whl"
    (tmp_path / "pyproject.toml").write_text(
        '[project]\ndependencies = ["example-needed>=1"]\n', encoding="utf-8"
    )
    (tmp_path / "pylock.dev.toml").write_text(
        '[[packages]]\nname = "example-needed"\nversion = "1.2"\n'
        f'wheels = [{{ url = "https://{INDEX}/packages/0a/{name}", '
        f'hashes = {{ sha256 = "{hashlib.sha256(file).hexdigest()}" }} }}]\n',
        encoding="utf-8",
    )
    folder = tmp_path / ".tool-cache/runtime-wheels"
    with _serve(certificate, [503, 200], file) as server:
        for _ in range(2):
            returned, errors = _make(tmp_path, certificate, server, "runtime-wheels")
            assert (returned, server.requests) == (0, 2), errors
        assert {path.name: path.read_bytes() for path in folder.iterdir()} == {name: file}
        server.file = b"other bytes"
        (folder / name).unlink()
        assert _make(tmp_path, certificate, server, "runtime-wheels")[0] == 2
        assert list(folder.iterdir()) == []


@pytest.mark.parametrize(
    "name", ["Makefile", ".devcontainer/setup.sh", ".github/workflows/codeql.yml"]
)
def test_every_download_tries_again(name: str) -> None:
    """Hold each curl command of the recipes, the container setup and the analysis to the same limits."""
    text = (ROOT / name).read_text(encoding="utf-8").replace("\\\n", " ")
    commands = [line for line in text.splitlines() if "curl --" in line]
    assert commands
    assert [command for command in commands if RETRIES not in command] == []
