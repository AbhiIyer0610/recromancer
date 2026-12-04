"""The MCP server: registers the two tools on the official SDK's ``MCPServer``.

This is the only module that imports the MCP SDK (contract C9). The tool logic lives
in ``recromancer.mcp.tools``; here ``ToolInputError`` and ``ToolFailure`` become the
SDK's ``ToolError``, whose fixed message the client reads. Tool parameters are typed
``object`` because the SDK echoes a rejected value back in its schema error text; the
input schema still advertises ``string`` so a model sends the right type.
"""

from __future__ import annotations

from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from recromancer.mcp.tools import GhostTools, ToolFailure, ToolInputError

__all__ = ["ASK_DESCRIPTION", "EVIDENCE_DESCRIPTION", "INSTRUCTIONS", "build_server"]

SERVER_NAME = "recromancer"
INSTRUCTIONS = (
    "Answers come only from the recorded work of one departed engineer. They are an AI "
    "reconstruction summarising that record, never the person."
)
ASK_DESCRIPTION = (
    "Ask a question of Priya Raman's recorded work (commits, pull requests, reviews, "
    "issues, design docs). Returns an AI reconstruction summarising that record, "
    "never the person, with numbered sources. Says so when the record is silent."
)
EVIDENCE_DESCRIPTION = (
    "Read one recorded item by its item id (from a source line of ask_priya): "
    "title, author, date and the body, cut to 4000 characters."
)

_QUESTION_SCHEMA = Field(
    description="The question, 1 to 1000 characters.",
    json_schema_extra={"type": "string"},
)
_ITEM_ID_SCHEMA = Field(
    description="The item id, for example from a source line of ask_priya.",
    json_schema_extra={"type": "string"},
)


def build_server(tools: GhostTools) -> MCPServer:
    """Build the server with ``ask_priya`` and ``read_evidence`` registered."""
    server = MCPServer(SERVER_NAME, instructions=INSTRUCTIONS)

    @server.tool(name="ask_priya", description=ASK_DESCRIPTION)
    async def ask_priya(
        question: Annotated[object, _QUESTION_SCHEMA],
    ) -> str:
        try:
            return await tools.ask_priya(question)
        except (ToolInputError, ToolFailure) as exc:
            raise ToolError(str(exc)) from None

    @server.tool(name="read_evidence", description=EVIDENCE_DESCRIPTION)
    async def read_evidence(
        item_id: Annotated[object, _ITEM_ID_SCHEMA],
    ) -> str:
        try:
            return await tools.read_evidence(item_id)
        except (ToolInputError, ToolFailure) as exc:
            raise ToolError(str(exc)) from None

    return server
