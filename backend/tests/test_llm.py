"""Step 6 tests. A fake model stands in for Groq, so no network or API key is needed."""
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.config import load_settings
from app.llm import chains
from app.llm.chains import LLMError, fit_text
from app.llm.groq_client import LLMConfigError, get_llm
from app.schemas.review import CodeReview, Finding, ImprovementPlan, RepoAnalysis


# ------------------------------------------------------------------ test doubles
class FakeStructured:
    """Mimics `llm.with_structured_output(Schema)`: invoke() returns queued results."""

    def __init__(self, outcomes, log):
        self.outcomes, self.log = list(outcomes), log

    def invoke(self, messages):
        self.log.append(messages)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeLLM:
    def __init__(self, outcomes=(), text="plain answer"):
        self.outcomes, self.text = list(outcomes), text
        self.messages: list = []
        self.schema = None

    def with_structured_output(self, schema):
        self.schema = schema
        return FakeStructured(self.outcomes, self.messages)

    def invoke(self, messages):
        self.messages.append(messages)
        if isinstance(self.text, Exception):
            raise self.text
        return SimpleNamespace(content=self.text)


def a_review(file="wrong.py"):
    return CodeReview(
        summary="Small file with one bug.", overall_quality="fair",
        findings=[Finding(severity="high", title="Division by zero", file=file, line=6,
                          explanation="b can be 0", suggestion="check b first")])


# ------------------------------------------------------------------ schemas
def test_schema_rejects_invalid_severity():
    with pytest.raises(ValidationError):
        Finding(severity="urgent", title="t", file="f", explanation="e", suggestion="s")


def test_schema_rejects_invalid_quality():
    with pytest.raises(ValidationError):
        CodeReview(summary="s", overall_quality="amazing")


def test_schema_defaults_are_empty_lists():
    assert CodeReview(summary="s", overall_quality="good").findings == []
    assert ImprovementPlan().improvements == []
    assert RepoAnalysis(purpose="p", architecture="a").tech_stack == []


# ------------------------------------------------------------------ helpers
def test_fit_text_truncates_long_text_and_keeps_short_text():
    assert fit_text("short", 100) == "short"
    long = fit_text("x" * 500, 100)
    assert long.startswith("x" * 100) and "truncated" in long and len(long) < 200


# ------------------------------------------------------------------ chains
def test_review_code_returns_structured_result_and_fixes_file_name():
    llm = FakeLLM([a_review()])
    review = chains.review_code(llm, "REVIEW PROMPT TEXT", "src/app.py")
    assert llm.schema is CodeReview
    assert review.findings[0].file == "src/app.py"            # file name forced to the real one
    system, human = llm.messages[0]
    assert system[0] == "system" and "READ-ONLY" in system[1]
    assert human == ("human", "REVIEW PROMPT TEXT")


def test_system_prompt_forbids_modifying_files():
    llm = FakeLLM([a_review()])
    chains.review_code(llm, "x", "a.py")
    assert "never change files" in llm.messages[0][0][1]


def test_bad_output_is_retried_once_then_succeeds():
    bad = ValueError("could not parse")
    llm = FakeLLM([bad, a_review()])
    review = chains.review_code(llm, "x", "a.py")
    assert len(llm.messages) == 2 and review.overall_quality == "fair"


def test_two_bad_outputs_raise_clear_error():
    llm = FakeLLM([ValueError("bad"), ValueError("bad again")])
    with pytest.raises(LLMError, match="CodeReview"):
        chains.review_code(llm, "x", "a.py")


def test_none_result_counts_as_bad_output():
    llm = FakeLLM([None, a_review()])
    assert chains.review_code(llm, "x", "a.py").summary


def test_network_error_is_not_retried_and_is_wrapped():
    llm = FakeLLM([ConnectionError("network down")])
    with pytest.raises(LLMError, match="ConnectionError"):
        chains.review_code(llm, "x", "a.py")
    assert len(llm.messages) == 1


def test_api_key_is_removed_from_error_messages(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_topsecret123")
    monkeypatch.setattr(chains, "get_settings", load_settings)
    llm = FakeLLM([RuntimeError("401 bad key gsk_topsecret123 rejected")])
    with pytest.raises(LLMError) as err:
        chains.review_code(llm, "x", "a.py")
    assert "gsk_topsecret123" not in str(err.value)
    assert "***" in str(err.value)


def test_long_material_is_truncated_before_sending():
    llm = FakeLLM([a_review()])
    chains.review_code(llm, "y" * 50_000, "a.py")
    sent = llm.messages[0][1][1]
    assert len(sent) < 13_000 and "truncated" in sent


def test_plan_improvements_sends_the_review_as_json():
    plan = ImprovementPlan(improvements=[])
    llm = FakeLLM([plan])
    result = chains.plan_improvements(llm, a_review("src/app.py"))
    assert llm.schema is ImprovementPlan and result is plan
    sent = json.loads(llm.messages[0][1][1])
    assert sent["findings"][0]["title"] == "Division by zero"
    assert "do not say anything has been applied" in llm.messages[0][0][1].lower()


def test_analyze_repository_includes_key_files():
    analysis = RepoAnalysis(purpose="p", architecture="a")
    llm = FakeLLM([analysis])
    chains.analyze_repository(llm, '{"name": "demo"}', {"requirements.txt": "flask"})
    material = llm.messages[0][1][1]
    assert '"name": "demo"' in material and "--- requirements.txt ---" in material and "flask" in material


def test_text_tasks_return_stripped_text():
    llm = FakeLLM(text="  # Title\n\nBody  \n")
    assert chains.generate_docs(llm, "docs prompt") == "# Title\n\nBody"
    assert chains.explain_code(FakeLLM(text="explained"), "p") == "explained"
    assert chains.answer_question(FakeLLM(text="answer"), "q?", "ctx") == "answer"


def test_answer_question_sends_question_and_context():
    llm = FakeLLM(text="ok")
    chains.answer_question(llm, "Where is divide used?", "src/routes.py:22: divide(a, b)")
    human = llm.messages[0][1][1]
    assert "Where is divide used?" in human and "src/routes.py:22" in human


def test_text_task_errors_are_wrapped():
    with pytest.raises(LLMError, match="TimeoutError"):
        chains.explain_code(FakeLLM(text=TimeoutError("slow")), "p")


# ------------------------------------------------------------------ Groq factory
def test_get_llm_without_key_gives_clear_error(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(LLMConfigError, match="GROQ_API_KEY"):
        get_llm(load_settings())


def test_get_llm_builds_groq_model_without_network(monkeypatch):
    pytest.importorskip("langchain_groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_fake_for_test")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    llm = get_llm(load_settings())
    assert type(llm).__name__ == "ChatGroq"
    assert llm.model_name == "openai/gpt-oss-120b"
    assert llm.temperature < 0.01      # langchain-groq turns 0 into 1e-08 (Groq rejects exactly 0)


def test_model_not_found_error_gives_a_hint():
    err = RuntimeError("Error code: 404 - model_not_found: The model `old-model` does not exist")
    with pytest.raises(LLMError, match="GROQ_MODEL"):
        chains.review_code(FakeLLM([err]), "x", "a.py")
