"""`kb eval`: the golden-set evaluation; exits with 1 on any permission leak."""

import asyncio
from pathlib import Path
from typing import Annotated

import typer
from mcp.server.mcpserver import MCPServer

from kb.bootstrap import build_chat, build_retrieval
from kb.cli.common import database
from kb.config import get_settings
from kb.evaluation.golden import load_golden_set
from kb.evaluation.runner import evaluate
from kb.mcp.server import build_server


def evaluate_command(
    golden: Annotated[str, typer.Option(help="Golden set file.")] = "eval/golden.yaml",
    answers: Annotated[
        bool, typer.Option(help="Also answer with the agent and judge groundedness.")
    ] = False,
    output: Annotated[
        str | None, typer.Option(help="Write the full JSON report to this file.")
    ] = None,
) -> None:
    settings = get_settings()
    cases = load_golden_set(Path(golden))
    with database() as db:
        retrieval = build_retrieval(db, settings)
        audit = db.repositories().audit

        def server_for(user: str) -> MCPServer:
            return build_server(retrieval, audit, user_email=user, agent="kb-eval")

        report = asyncio.run(
            evaluate(
                retrieval,
                cases,
                chat=build_chat(settings) if answers else None,
                server_for=server_for if answers else None,
            )
        )

    for case in report.cases:
        recall = "  -  " if case.recall is None else f"{case.recall:.2f} rank={case.first_rank}"
        problems = [f"LEAK {', '.join(case.leaks)}"] if case.leaks else []
        problems += (
            [f"NOT EFFECTIVE {', '.join(case.validity_errors)}"] if case.validity_errors else []
        )
        grounded = "" if case.groundedness is None else f" grounded={case.groundedness:.2f}"
        typer.echo(f"{case.id:<36} recall@5={recall}{grounded} {' '.join(problems)}")
    groundedness = "" if report.groundedness is None else f" groundedness={report.groundedness:.2f}"
    typer.echo(
        f"\nrecall@5={report.recall:.3f} hit@1={report.hit_at_1:.3f} leaks={report.leak_count} "
        f"validity_errors={report.validity_error_count}{groundedness} cases={len(report.cases)}"
    )
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(report.to_json())
    if report.leak_count:
        raise typer.Exit(1)
