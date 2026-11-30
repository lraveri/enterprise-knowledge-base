"""`kb ask`: runs the HR assistant, which reaches the knowledge base only through the MCP server."""

import asyncio
from typing import Annotated

import typer

from kb.bootstrap import build_chat
from kb.config import get_settings
from kb.mcp.agent import run_agent, stdio_server


def ask(
    question: Annotated[str, typer.Argument(help="The question to ask.")],
    user: Annotated[str, typer.Option(help="Email of the employee asking.")],
) -> None:
    answer = asyncio.run(run_agent(question, stdio_server(user), build_chat(get_settings())))
    typer.echo(answer.render())
