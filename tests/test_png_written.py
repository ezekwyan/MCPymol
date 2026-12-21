"""``png`` succeeds only when a file was actually written.

PyMOL reports a failed image write by printing it, not by raising, so the
plugin answered success whether or not a file appeared.  The check lives in the
plugin: only PyMOL's process knows how PyMOL resolves the filename (its working
directory, ``~``, variables, the appended ``.png``).
"""

import os
import sys
import threading
from unittest.mock import patch

import pytest

mock_pymol = sys.modules["pymol"]

import mcpymol.plugin as plugin_module
from mcpymol.plugin import PyMOLSocketServer
from mcpymol.primitives import png

PNG_BYTES = b"\x89PNG\r\n\x1a\n....IEND\xae\x42\x60\x82"


def _pymol_path(filename):
    """The file cmd.png would write for ``filename``."""
    if not filename.endswith(".png"):
        filename += ".png"
    return os.path.expandvars(os.path.expanduser(filename))


def _write(filename, *args, **kwargs):
    with open(_pymol_path(filename), "wb") as fh:
        fh.write(PNG_BYTES)


def _write_nothing(filename, *args, **kwargs):
    pass


@pytest.fixture
def run_png(monkeypatch, tmp_path):
    """Run a ``png`` request with ``writer`` standing in for ``cmd.png``."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(plugin_module, "_PNG_WRITE_TIMEOUT", 0.3, raising=False)

    def expand(path):
        return os.path.expandvars(os.path.expanduser(path))

    def run(filename, writer):
        # patch.object, not monkeypatch: the latter deletes an auto-created
        # attribute from the shared PyMOL mock when it undoes itself.
        with (
            patch.object(mock_pymol.cmd, "exp_path", expand),
            patch.object(mock_pymol.cmd, "png", writer),
        ):
            return PyMOLSocketServer().handle_request({"action": "png", "args": [filename]})

    return run


def test_a_missing_directory_is_an_error(run_png, tmp_path):
    target = tmp_path / "no_such_dir" / "shot.png"

    res = run_png(str(target), _write_nothing)

    assert res["status"] == "error"
    assert str(target.parent) in res["error"]


def test_no_file_after_success_is_an_error(run_png, tmp_path):
    res = run_png("shot.png", _write_nothing)

    assert res["status"] == "error"
    assert str(tmp_path / "shot.png") in res["error"]


def test_an_older_file_at_the_path_does_not_count(run_png, tmp_path):
    old = tmp_path / "shot.png"
    old.write_bytes(PNG_BYTES)

    res = run_png(str(old), _write_nothing)

    assert res["status"] == "error"
    assert old.read_bytes() == PNG_BYTES, "the check must not touch the old file"


def test_overwriting_an_older_file_is_a_success(run_png, tmp_path):
    old = tmp_path / "shot.png"
    old.write_bytes(PNG_BYTES)
    os.utime(old, (0, 0))

    res = run_png(str(old), _write)

    assert res["status"] == "success"


def test_the_reply_names_where_pymol_put_a_relative_path(run_png, tmp_path):
    res = run_png("shot", _write)

    assert res["status"] == "success"
    assert res["result"] == {"path": str(tmp_path / "shot.png"), "bytes": len(PNG_BYTES)}


def test_a_file_written_after_cmd_png_returns_is_waited_for(run_png):
    """In the GUI the frame grab can be written at the next redraw."""

    def write_later(filename, *args, **kwargs):
        threading.Timer(0.1, _write, [filename]).start()

    res = run_png("late.png", write_later)

    assert res["status"] == "success"


@patch("mcpymol.bridge.send_request")
def test_the_tool_reports_the_written_file(mock_sr):
    mock_sr.return_value = {"status": "success", "result": {"path": "/x/shot.png", "bytes": 12}}

    assert png("shot") == "Saved PNG to /x/shot.png (12 bytes)."
