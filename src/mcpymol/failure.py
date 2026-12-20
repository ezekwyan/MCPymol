"""A tool reply that reports a failure.

Tools answer in prose, and an error used to be prose like any other: a
rejected command came back as an ordinary result, so an MCP client — and the
model reading it — had to guess from the wording whether the call worked.
``Failure`` marks the text as an error without changing what it says. It is
still a ``str``, so code and tests that call a tool function directly keep
reading the same message; the MCP boundary in :mod:`mcpymol.app` turns it into
a result with ``isError: true``.

Concatenating keeps the mark (``Failure("x") + note`` and ``"x" + Failure``
are both failures), because several tools append a warnings note to whatever
they return. An f-string does not keep it: wrap the finished text instead.

This module imports nothing from the package, so any layer can use it.
"""

from typing import Any


class Failure(str):
    """Text a tool returns when it could not do what it was asked."""

    __slots__ = ()

    def __add__(self, other: Any) -> "Failure":
        return Failure(str.__add__(self, other))

    def __radd__(self, other: Any) -> "Failure":
        if not isinstance(other, str):
            return NotImplemented
        return Failure(str.__add__(other, self))
