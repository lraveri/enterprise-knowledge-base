"""`kb` command line: registers the commands defined in the sibling modules.

`main` is the entry point: it turns knowledge base errors into a one-line message and exit code 1.
"""

import logging
from importlib.metadata import version as package_version

import typer

from kb.cli.admin import reembed, reset
from kb.cli.ask import ask
from kb.cli.db import app as db_app
from kb.cli.evaluate import evaluate_command
from kb.cli.serve import serve
from kb.cli.status import status
from kb.cli.sync import sync
from kb.config import get_settings
from kb.errors import KbError
from kb.logger import configure_logging

logger = logging.getLogger(__name__)

app = typer.Typer(
    help="HR policy knowledge base: sync sources, serve agents over MCP, ask questions, evaluate.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)


@app.callback()
def configure() -> None:
    configure_logging(get_settings())


@app.command(help="Print the package version.")
def version() -> None:
    typer.echo(package_version("kb"))


app.add_typer(db_app, name="db")
app.command(help="Run one sync cycle (or keep running with --watch).")(sync)
app.command(help="Ask the HR assistant a question as a given employee.")(ask)
app.command(help="Run the MCP server on stdio, acting for USER_EMAIL (or --user).")(serve)
app.command(help="Show the freshness and counts of every source.")(status)
app.command(help="Re-embed every item from its stored sections, without reading the sources.")(
    reembed
)
app.command(help="Delete all knowledge base data.")(reset)
app.command(name="eval", help="Run the golden set: recall@5, permission leaks, validity errors.")(
    evaluate_command
)


def main() -> None:
    try:
        app()
    except KbError as error:
        logger.debug("command failed", exc_info=True)
        typer.echo(f"error: {error}", err=True)
        raise SystemExit(1) from error
