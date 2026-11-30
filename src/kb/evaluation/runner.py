"""Offline evaluation over the golden set (system-design.md §10.1).

Retrieval is measured as each case's user: recall@5 and hit@1 of the expected policies, permission leaks
(forbidden policies anywhere in the top 20, must be zero) and validity errors (policies that are
readable but not currently effective). With answers enabled, the agent answers through the MCP
gateway and Claude judges whether the answer is supported by the evidence; that score is
indicative, not a calibrated metric. The judge sees every tool result the agent received, not
only a fresh search, otherwise answers built from several searches are wrongly marked unsupported.
"""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from kb.evaluation.golden import GoldenCase
from kb.models import policy_slug
from kb.providers.protocols import ChatProvider, user_message
from kb.retrieval.service import RetrievalService

RECALL_K = 5
LEAK_K = 20
JUDGE_PROMPT = """You check whether an HR assistant's answer is supported by the tool results it received.
The tool results are everything the assistant saw: search evidence (with citation, applies_to_user and
stale flags), full policies it read, and source status. Statements about applicability or freshness are
supported when the corresponding flags support them.
Reply with JSON only: {"grounded": true or false, "score": number from 0 to 1, "reason": "short reason"}.
An answer that says it could not find the information is grounded when the evidence does not contain it."""


@dataclass(slots=True)
class CaseResult:
    id: str
    user: str
    returned: list[str]
    recall: float | None
    first_rank: int | None
    leaks: list[str]
    validity_errors: list[str]
    answer: str | None = None
    grounded: bool | None = None
    groundedness: float | None = None
    judge_reason: str | None = None


@dataclass(slots=True)
class EvalReport:
    cases: list[CaseResult] = field(default_factory=list)

    @property
    def recall(self) -> float:
        scored = [case.recall for case in self.cases if case.recall is not None]
        return sum(scored) / len(scored) if scored else 1.0

    @property
    def hit_at_1(self) -> float:
        scored = [case.first_rank == 1 for case in self.cases if case.recall is not None]
        return sum(scored) / len(scored) if scored else 1.0

    @property
    def leak_count(self) -> int:
        return sum(len(case.leaks) for case in self.cases)

    @property
    def validity_error_count(self) -> int:
        return sum(len(case.validity_errors) for case in self.cases)

    @property
    def groundedness(self) -> float | None:
        scored = [case.groundedness for case in self.cases if case.groundedness is not None]
        return sum(scored) / len(scored) if scored else None

    def to_json(self) -> str:
        summary = {
            "recall_at_5": round(self.recall, 3),
            "hit_at_1": round(self.hit_at_1, 3),
            "leaks": self.leak_count,
            "validity_errors": self.validity_error_count,
            "groundedness": round(self.groundedness, 3) if self.groundedness is not None else None,
        }
        return json.dumps(
            {"summary": summary, "cases": [asdict(case) for case in self.cases]}, indent=2
        )


def evaluate_retrieval(retriever: RetrievalService, case: GoldenCase) -> CaseResult:
    wide = [
        policy_slug(e.item_id)
        for e in retriever.search(case.user, case.question, top_k=LEAK_K).evidence
    ]
    top = list(dict.fromkeys(wide[:RECALL_K]))
    recall = (
        len(set(case.expected_items) & set(top)) / len(case.expected_items)
        if case.expected_items
        else None
    )
    ranks = [position for position, item in enumerate(top, start=1) if item in case.expected_items]
    return CaseResult(
        id=case.id,
        user=case.user,
        returned=top,
        recall=recall,
        first_rank=ranks[0] if ranks else None,
        leaks=sorted(set(case.forbidden_items) & set(wide)),
        validity_errors=sorted(set(case.excluded_items) & set(wide)),
    )


def judge(
    chat: ChatProvider, question: str, *, answer: str, evidence: list[dict[str, Any]]
) -> tuple[bool, float, str]:
    prompt = (
        f"Question: {question}\n\nTool results:\n{json.dumps(evidence, ensure_ascii=False, indent=1)}\n\n"
        f"Answer:\n{answer}"
    )
    text = chat.converse(JUDGE_PROMPT, [user_message(prompt)], []).text
    try:
        verdict = json.loads(text[text.index("{") : text.rindex("}") + 1])
        return bool(verdict["grounded"]), float(verdict["score"]), str(verdict.get("reason", ""))
    except (ValueError, KeyError, TypeError):
        return False, 0.0, f"judge reply not parsable: {text[:200]}"


async def evaluate(
    retriever: RetrievalService,
    cases: list[GoldenCase],
    *,
    chat: ChatProvider | None = None,
    server_for: Callable[[str], Any] | None = None,
) -> EvalReport:
    from kb.mcp.agent import run_agent

    report = EvalReport()
    for case in cases:
        result = evaluate_retrieval(retriever, case)
        if chat is not None and server_for is not None:
            answer = await run_agent(case.question, server_for(case.user), chat)
            result.answer = answer.text
            result.grounded, result.groundedness, result.judge_reason = judge(
                chat, case.question, answer=answer.text, evidence=answer.tool_results
            )
        report.cases.append(result)
    return report
