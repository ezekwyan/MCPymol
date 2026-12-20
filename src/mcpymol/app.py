"""The shared MCP application object.

Kept in its own module so every tool module can register against the same
instance without importing each other — the tool modules import ``mcp`` from
here, and ``mcpymol.server`` imports the tool modules.
"""

import functools
import os
import sys
import threading
from collections.abc import Callable
from importlib.metadata import PackageNotFoundError, version
from typing import Any, TypeVar

from mcp import MCPError
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from mcpymol.failure import Failure

_F = TypeVar("_F", bound=Callable[..., Any])

try:
    _VERSION = version("mcpymol")
except PackageNotFoundError:  # a source tree that was never installed
    _VERSION = ""

# Synchronizes tool execution across mcp 2.x worker threads so multi-step
# operations on the single shared PyMOL session cannot interleave.
SESSION_LOCK = threading.RLock()

# Provably read-only tools: these only query PyMOL or read local headers and
# never mutate objects, representations, settings, coordinates, or files.
# Note: `atom_properties` is intentionally excluded because `cmd.iterate`
# evaluates its expression as Python per atom; `interface_report` is excluded
# because it creates/deletes temporary objects during SASA calculation.
READ_ONLY_TOOLS: frozenset[str] = frozenset(
    {
        "contact_report",
        "count_atoms",
        "get_sequence",
        "help",
        "intra_rms",
        "list_chains",
        "list_ligands",
        "list_objects",
        "ls",
        "map_info",
        "pwd",
        "rms_cur",
        "sasa",
        "structure_info",
    }
)

# Tools that delete/replace session objects, mutate coordinates or atom state,
# write files to disk, or execute arbitrary commands.
DESTRUCTIVE_TOOLS: frozenset[str] = frozenset(
    {
        "align",
        "alter",
        "alter_state",
        "atom_properties",
        "bond",
        "delete",
        "execute_pymol_command",
        "fetch_alphafold",
        "fetch_structure",
        "h_add",
        "h_fill",
        "intra_fit",
        "load_ensemble",
        "load_map",
        "load_session",
        "load_structure",
        "morph_states",
        "move",
        "mpng",
        "png",
        "print_export",
        "remove",
        "render",
        "reset",
        "restore_bfactors",
        "save",
        "save_session",
        "sculpt_iterate",
        "set_symmetry",
        "super",
        "system",
        "turntable",
        "unbond",
    }
)

# Tools that reach external network APIs or arbitrary OS/Python execution.
OPEN_WORLD_TOOLS: frozenset[str] = frozenset(
    {
        "conservation_view",
        "execute_pymol_command",
        "fetch_alphafold",
        "fetch_structure",
        "structure_info",
        "system",
    }
)

# Tools whose effect is relative/incremental rather than idempotent.
NON_IDEMPOTENT_TOOLS: frozenset[str] = frozenset(
    {
        "alter",
        "alter_state",
        "atom_properties",
        "backward",
        "execute_pymol_command",
        "fab",
        "forward",
        "fragment",
        "move",
        "sculpt_iterate",
        "symexp",
        "system",
        "turn",
    }
)


# ── Which tools a client sees ────────────────────────────────────────────────
#
# Clients that do not load tools on demand (Claude Desktop, Gemini CLI) send
# every tool's schema to the model on each turn. With all 135 that is about
# 140 kB of JSON: context the conversation cannot use, and a longer list for
# the model to pick from. Two families account for most of it:
#
# - ``primitives``: one tool per ``pymol.cmd`` function. ``execute_pymol_command``
#   already runs any of them, so by default only the ones a model composes with
#   most often are registered (CORE_PRIMITIVES).
# - ``cryoem``: the ``mcpymol.wiggles`` maps, occupancy and ensemble tools, a
#   specialist kit with the largest schemas in the package.
#
# The views, reports, loaders, rendering and print tools are always there.
# MCPYMOL_TOOLSET adds families (``core,cryoem``) or turns everything on
# (``full``); MCPYMOL_EXTRA_TOOLS adds single tools by name.

CORE_PRIMITIVES: frozenset[str] = frozenset(
    {
        "align",
        "angle",
        "as",
        "cartoon",
        "center",
        "color",
        "count_atoms",
        "create",
        "delete",
        "dihedral",
        "distance",
        "execute_pymol_command",
        "hide",
        "label",
        "orient",
        "reset",
        "rms_cur",
        "sasa",
        "select",
        "set",
        "show",
        "spectrum",
        "super",
        "turn",
        "zoom",
    }
)

TOOL_GROUPS: tuple[str, ...] = ("core", "primitives", "cryoem")


def _group_of(tool_name: str, module: str) -> str:
    if module == "mcpymol.primitives" and tool_name not in CORE_PRIMITIVES:
        return "primitives"
    if module.startswith("mcpymol.wiggles"):
        return "cryoem"
    return "core"


def _read_toolset(value: str) -> frozenset[str]:
    """The groups ``MCPYMOL_TOOLSET`` turns on; ``core`` is always one."""
    groups = {"core"}
    for word in (w.strip().lower() for w in value.split(",")):
        if not word:
            continue
        if word == "full":
            groups.update(TOOL_GROUPS)
        elif word in TOOL_GROUPS:
            groups.add(word)
        else:
            print(
                f"MCPymol: MCPYMOL_TOOLSET names no group {word!r} "
                f"(groups: {', '.join(TOOL_GROUPS)}, or full); ignoring it.",
                file=sys.stderr,
            )
    return frozenset(groups)


TOOLSET: frozenset[str] = _read_toolset(os.environ.get("MCPYMOL_TOOLSET", "core"))
EXTRA_TOOLS: frozenset[str] = frozenset(
    name.strip() for name in os.environ.get("MCPYMOL_EXTRA_TOOLS", "").split(",") if name.strip()
)

# Every tool defined, and those the toolset left unregistered; filled in as the
# tool modules are imported. A hidden tool is still importable and callable
# from Python.
ALL_TOOLS: set[str] = set()
HIDDEN_TOOLS: set[str] = set()


def _registered(tool_name: str, module: str) -> bool:
    return _group_of(tool_name, module) in TOOLSET or tool_name in EXTRA_TOOLS


def warn_unknown_extra_tools() -> None:
    """Name any ``MCPYMOL_EXTRA_TOOLS`` entry that is not a tool at all.

    Called once every tool module is imported. A typo would otherwise leave
    the tool missing with nothing to say why.
    """
    unknown = sorted(EXTRA_TOOLS - ALL_TOOLS)
    if unknown:
        print(
            f"MCPymol: MCPYMOL_EXTRA_TOOLS names no such tool: {', '.join(unknown)}.",
            file=sys.stderr,
        )


def _instructions(groups: frozenset[str]) -> str:
    """What the model is told about the tools it was not given."""
    text = (
        "MCPymol drives a running PyMOL. Prefer the *_view presets and the *_report "
        "tools; call render to see the result. execute_pymol_command runs any PyMOL "
        "command that has no tool of its own."
    )
    off = [g for g in TOOL_GROUPS if g not in groups]
    if "cryoem" in off:
        text += (
            " The cryo-EM and ensemble tools (load_map, density_view, occupancy_view, "
            "qscore_view, local_resolution_view, load_ensemble and others) are switched "
            "off in this server; if the user needs them, tell them to set "
            "MCPYMOL_TOOLSET=core,cryoem in the MCP server's environment."
        )
    return text


def _tool_annotations(tool_name: str) -> ToolAnnotations:
    """Return conservative MCP ToolAnnotations for ``tool_name``."""
    read_only = tool_name in READ_ONLY_TOOLS
    return ToolAnnotations(
        read_only_hint=read_only,
        destructive_hint=False if read_only else (tool_name in DESTRUCTIVE_TOOLS),
        idempotent_hint=True if read_only else (tool_name not in NON_IDEMPOTENT_TOOLS),
        open_world_hint=tool_name in OPEN_WORLD_TOOLS,
    )


class _MCPymolServer(MCPServer):
    def tool(self, *args: Any, **kwargs: Any) -> Callable[[_F], _F]:
        def decorator(fn: _F) -> _F:
            tool_name = kwargs.get("name") or (
                args[0] if args and isinstance(args[0], str) else fn.__name__
            )
            ALL_TOOLS.add(tool_name)
            if not _registered(tool_name, fn.__module__):
                HIDDEN_TOOLS.add(tool_name)
                return fn
            call_kwargs = dict(kwargs)
            if "annotations" not in call_kwargs:
                call_kwargs["annotations"] = _tool_annotations(tool_name)
            register = super(_MCPymolServer, self).tool(*args, **call_kwargs)

            @functools.wraps(fn)
            def serialized(*a: Any, **kw: Any) -> Any:
                with SESSION_LOCK:
                    try:
                        result = fn(*a, **kw)
                    except (ToolError, MCPError):
                        raise
                    except Exception as exc:
                        raise ToolError(str(exc)) from exc
                # A tool that could not do what it was asked says so in its
                # own words; the client gets those words with isError set,
                # rather than as a result it has to read as success.
                if isinstance(result, Failure):
                    raise ToolError(str(result))
                return result

            register(serialized)
            return fn

        return decorator


mcp = _MCPymolServer("MCPymol", version=_VERSION, instructions=_instructions(TOOLSET))
