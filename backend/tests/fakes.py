"""Fake language model shared by workflow tests: answers instantly, never uses the network."""
from types import SimpleNamespace

from app.schemas.review import (CodeReview, Finding, Improvement, ImprovementPlan,
                                RepoAnalysis)


def make_review(file="x.py", severity="high", quality="fair", with_finding=True):
    findings = [Finding(severity=severity, title=f"Problem in {file}", file=file, line=3,
                        explanation="something is wrong", suggestion="fix it")] if with_finding else []
    return CodeReview(summary="s", overall_quality=quality, findings=findings)


class ScriptedLLM:
    """`with_structured_output(Schema).invoke(...)` returns a canned object for that schema.

    `reviews` may be a list of CodeReview objects (used in order) or exceptions to raise.
    """

    def __init__(self, reviews=None, text="# Generated docs"):
        self.reviews = list(reviews or [make_review()])
        self.calls: list[str] = []
        self.text = text

    def with_structured_output(self, schema):
        llm = self

        class Runner:
            def invoke(self, messages):
                llm.calls.append(schema.__name__)
                if schema is RepoAnalysis:
                    return RepoAnalysis(purpose="A demo project.", tech_stack=["Python"],
                                        architecture="Single package.", entry_points=["src/app.py"])
                if schema is CodeReview:
                    item = llm.reviews.pop(0) if len(llm.reviews) > 1 else llm.reviews[0]
                    if isinstance(item, Exception):
                        raise item
                    return item.model_copy(deep=True)
                if schema is ImprovementPlan:
                    return ImprovementPlan(improvements=[Improvement(
                        title="Validate input", rationale="avoid crashes",
                        files=["src/app.py"], effort="small")])
                raise AssertionError(f"unexpected schema {schema}")

        return Runner()

    def invoke(self, messages):
        self.calls.append("text")
        return SimpleNamespace(content=self.text)
