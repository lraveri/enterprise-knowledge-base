"""`kb serve`: the MCP server on stdio, acting for one employee."""

from typing import Annotated

import typer

from kb.bootstrap import build_retrieval
from kb.cli.common import database
from kb.config import get_settings
from kb.mcp.server import build_server


def serve(
    user: Annotated[str | None, typer.Option(help="Overrides USER_EMAIL.")] = None,
    agent: Annotated[str, typer.Option(help="Agent name recorded in the audit log.")] = "kb-agent",
) -> None:
    settings = get_settings()
    with database() as db:
        retrieval = build_retrieval(db, settings)
        server = build_server(
            retrieval, db.repositories().audit, user_email=user or settings.user_email, agent=agent
        )
        server.run("stdio")
