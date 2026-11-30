"""`kb db`: schema management. Migrations run only here, never as a side effect of other commands."""

import typer

from kb.bootstrap import upgrade_database
from kb.config import get_settings

app = typer.Typer(help="Database schema management.", no_args_is_help=True)


@app.command(help="Apply all pending migrations.")
def upgrade() -> None:
    upgrade_database(get_settings())
    typer.echo("database schema is up to date")
