"""`kb status`: freshness and counts of every source. Needs the database only."""

from datetime import UTC, datetime, timedelta

import typer

from kb.cli.common import database
from kb.config import get_settings
from kb.retrieval.service import source_statuses


def status() -> None:
    slo = timedelta(seconds=get_settings().freshness_slo_seconds)
    with database() as db:
        repos = db.repositories()
        statuses = source_statuses(repos.sync_states, freshness_slo=slo, now=datetime.now(UTC))
        chunks = repos.items.chunk_count()
    for source in statuses.values():
        freshness = "fresh" if source.within_slo else "STALE"
        typer.echo(
            f"{source.source:<10} {freshness:<6} last_completed={source.last_completed_at} "
            f"items={source.items_seen} errors={len(source.errors)}"
        )
    typer.echo(f"chunks: {chunks}")
