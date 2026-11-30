"""Maintenance commands: re-embed the chunks and reset the knowledge base."""

import json
from typing import Annotated

import typer

from kb.bootstrap import build_sync
from kb.cli.common import database
from kb.config import get_settings


def reembed() -> None:
    with database() as db:
        _, content = build_sync(db, get_settings())
        report = content.reembed()
    typer.echo(f"re-embedded {report.reembedded} items, errors={len(report.errors)}")
    if report.errors:
        typer.echo(json.dumps(report.errors, indent=2), err=True)
        raise typer.Exit(1)


def reset(
    yes: Annotated[bool, typer.Option("--yes", help="Confirm the deletion.")] = False,
) -> None:
    if not yes:
        typer.echo("Refusing to reset without --yes.", err=True)
        raise typer.Exit(1)
    with database() as db:
        db.reset()
    typer.echo("knowledge base reset")
