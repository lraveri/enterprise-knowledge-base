"""`kb sync`: one sync cycle, or a loop that survives transient failures with `--watch`.

In `--watch` mode each cycle opens its own connection, so a database restart between cycles
needs no reconnection logic.
"""

import logging
import time
from typing import Annotated

import typer

from kb.bootstrap import build_sync
from kb.cli.common import database
from kb.config import get_settings
from kb.ingestion.models import CycleReport
from kb.ingestion.service import run_cycle

logger = logging.getLogger(__name__)


def sync(
    watch: Annotated[bool, typer.Option(help="Repeat the cycle every --interval seconds.")] = False,
    interval: Annotated[int, typer.Option(help="Seconds between cycles in --watch mode.")] = 30,
) -> None:
    while True:
        started = time.monotonic()
        try:
            report = _cycle()
        except Exception:
            if not watch:
                raise
            logger.warning(
                "sync cycle failed, retrying", extra={"retry_in_seconds": interval}, exc_info=True
            )
            time.sleep(interval)
            continue
        _print(report)
        typer.echo(f"cycle finished in {time.monotonic() - started:.1f}s")
        if not watch:
            if not (report.directory.available and report.policies.available):
                raise typer.Exit(1)
            return
        time.sleep(interval)


def _cycle() -> CycleReport:
    with database() as db:
        directory, content = build_sync(db, get_settings())
        return run_cycle(directory, content)


def _print(report: CycleReport) -> None:
    for source in (report.directory, report.policies):
        state = "ok" if source.available else "UNAVAILABLE"
        typer.echo(
            f"{source.source:<10} {state:<11} seen={source.items_seen} added={source.added} "
            f"updated={source.updated} deleted={source.deleted} reembedded={source.reembedded} "
            f"metadata_updates={source.metadata_updates}"
        )
        for error in source.errors:
            typer.echo(f"  error {error['item_id']}: {error['reason']}", err=True)
