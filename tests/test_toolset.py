"""Which tools a client sees, per MCPYMOL_TOOLSET.

The rest of the suite runs with the full toolset (conftest sets it), so the
default is checked here in fresh interpreters: the variable is read once, at
import.
"""

import json
import os
import subprocess
import sys

import pytest

_PROBE = """
import asyncio, json, sys
from unittest.mock import MagicMock
sys.modules.setdefault("pymol", MagicMock())
import mcpymol.server
from mcpymol.app import mcp
tools = asyncio.run(mcp.list_tools())
print(json.dumps({
    "names": sorted(t.name for t in tools),
    "bytes": len(json.dumps([t.model_dump(mode="json", exclude_none=True) for t in tools])),
    "instructions": mcp.instructions,
}))
"""


def _tools(toolset=None, extra=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("MCPYMOL_")}
    if toolset is not None:
        env["MCPYMOL_TOOLSET"] = toolset
    if extra is not None:
        env["MCPYMOL_EXTRA_TOOLS"] = extra
    out = subprocess.run(
        [sys.executable, "-c", _PROBE], env=env, capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout), out.stderr


@pytest.fixture(scope="module")
def default():
    return _tools()[0]


@pytest.fixture(scope="module")
def full():
    return _tools("full")[0]


def test_full_is_every_tool(full):
    assert len(full["names"]) == 135


def test_the_default_drops_rare_primitives_and_cryoem(default, full):
    names = set(default["names"])

    assert len(names) < len(full["names"]) / 2
    assert default["bytes"] < 0.6 * full["bytes"]
    for kept in (
        "execute_pymol_command",
        "show",
        "color",
        "fetch_structure",
        "render",
        "ligand_view",
        "contact_report",
        "print_export",
        "conservation_view",
    ):
        assert kept in names
    for dropped in ("util_cbag", "mset", "sculpt_iterate", "load_map", "density_view"):
        assert dropped not in names


def test_the_default_tells_the_model_how_to_get_cryoem(default, full):
    assert "MCPYMOL_TOOLSET=core,cryoem" in default["instructions"]
    assert "MCPYMOL_TOOLSET" not in full["instructions"]


def test_cryoem_can_be_added_alone(default):
    names = set(_tools("core,cryoem")[0]["names"])

    assert {"load_map", "density_view", "qscore_view"} <= names
    assert "util_cbag" not in names
    assert set(default["names"]) < names


def test_single_tools_can_be_added_by_name(default):
    names = set(_tools(extra="util_cbag, mset")[0]["names"])

    assert names == set(default["names"]) | {"util_cbag", "mset"}


def test_a_typo_is_reported_not_silently_ignored():
    data, err = _tools(toolset="core,cryo", extra="util_cbagg")

    assert "'cryo'" in err
    assert "util_cbagg" in err
    assert "load_map" not in data["names"]
