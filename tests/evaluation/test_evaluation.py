from pathlib import Path

import pytest
from support.builders import make_retrieval
from support.scenarios import TODAY

from kb.evaluation.golden import load_golden_set
from kb.evaluation.runner import evaluate, judge
from kb.mcp.server import build_server
from kb.providers.fake import FakeChatProvider
from kb.providers.protocols import ChatTurn

pytestmark = pytest.mark.integration

GOLDEN = Path(__file__).resolve().parents[2] / "eval" / "golden.yaml"


async def test_golden_set_has_no_leaks_or_validity_errors_with_the_fake_provider(
    synced, repos
) -> None:
    _, embedder, index, _ = synced
    retriever = make_retrieval(repos, index, embedder, today=lambda: TODAY)
    report = await evaluate(retriever, load_golden_set(GOLDEN))
    assert report.leak_count == 0
    assert report.validity_error_count == 0
    assert report.recall > 0.6
    assert '"leaks": 0' in report.to_json()


async def test_answers_are_judged(synced, repos) -> None:
    _, embedder, index, _ = synced
    retriever = make_retrieval(repos, index, embedder, today=lambda: TODAY)
    case = load_golden_set(GOLDEN)[:1]
    report = await evaluate(
        retriever,
        case,
        chat=FakeChatProvider(),
        server_for=lambda user: build_server(
            retriever, repos.audit, user_email=user, agent="kb-eval"
        ),
    )
    assert report.cases[0].answer
    assert report.cases[0].groundedness is not None


class JudgeReply:
    def __init__(self, text: str) -> None:
        self.text = text
        self.model_id = "judge"

    def converse(self, system, messages, tools) -> ChatTurn:
        return ChatTurn(text=self.text)


def test_judge_parses_json_inside_text() -> None:
    reply = JudgeReply('Sure: {"grounded": true, "score": 0.9, "reason": "cited"}')
    assert judge(reply, "q", answer="a", evidence=[]) == (True, 0.9, "cited")


def test_unparsable_judge_reply_counts_as_not_grounded() -> None:
    grounded, score, reason = judge(JudgeReply("no json"), "q", answer="a", evidence=[])
    assert (grounded, score) == (False, 0.0) and "not parsable" in reason


def test_null_judge_score_counts_as_not_grounded() -> None:
    grounded, score, _ = judge(
        JudgeReply('{"grounded": false, "score": null}'), "q", answer="a", evidence=[]
    )
    assert (grounded, score) == (False, 0.0)
