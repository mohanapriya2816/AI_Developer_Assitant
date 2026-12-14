"""The AI tasks. Each function takes a LangChain chat model plus text and returns a result.

Why the model is a parameter: tests can pass a fake model, and the LangGraph workflow
(Step 7) just calls these functions.

Structured output: `llm.with_structured_output(Schema)` makes the model answer in the
shape of a Pydantic class (see app/schemas/review.py).
"""
from pydantic import ValidationError

from app.config import get_settings
from app.schemas.review import CodeReview, ImprovementPlan, RepoAnalysis

# Groq's free tier limits tokens per minute, so prompts are kept small.
MAX_PROMPT_CHARS = 12_000

RULES = (
    "You are a careful, honest senior software engineer helping a student. "
    "You are READ-ONLY: you never change files and you never claim that you did. "
    "Base every statement on the material provided. If something is not visible in it, "
    "say it is unknown instead of guessing. Keep answers concise and concrete."
)


class LLMError(Exception):
    """The AI request failed (bad output twice, network, rate limit...)."""


def fit_text(text: str, limit: int = MAX_PROMPT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n... [truncated to fit the model's size limit]"


def _friendly(exc: Exception) -> str:
    """Error text for the UI: key removed, plus a hint for the most common setup problem."""
    message = _redact(f"{type(exc).__name__}: {exc}")
    if "model_not_found" in message or "does not exist or you do not have access" in message:
        message += (" | Hint: set GROQ_MODEL in backend/.env to a current model "
                    "(see console.groq.com/docs/models), e.g. openai/gpt-oss-120b.")
    return message


def _redact(message: str) -> str:
    """Remove any API key / token from an error message before it can reach the UI or logs."""
    settings = get_settings()
    for secret in (settings.groq_api_key, settings.github_token):
        if secret:
            message = message.replace(secret, "***")
    return message


def _messages(task: str, material: str) -> list[tuple[str, str]]:
    return [("system", f"{RULES}\n\n{task}"), ("human", fit_text(material))]


def _structured(llm, schema, task: str, material: str):
    """Ask for a structured answer. One retry if the model's output does not fit the schema."""
    runnable = llm.with_structured_output(schema, method="json_schema")
    messages = _messages(task, material)
    last_error: Exception | None = None
    for _attempt in range(2):
        try:
            result = runnable.invoke(messages)
            if result is None:
                raise ValueError("model returned no structured output")
            return result
        except (ValidationError, ValueError) as exc:     # OutputParserException is a ValueError
            last_error = exc
        except Exception as exc:                          # network, rate limit, auth...
            raise LLMError(_friendly(exc)) from None
    raise LLMError(f"The model did not return a valid {schema.__name__}: {type(last_error).__name__}")


def _text(llm, task: str, material: str) -> str:
    try:
        return str(llm.invoke(_messages(task, material)).content).strip()
    except Exception as exc:
        raise LLMError(_friendly(exc)) from None


# ------------------------------------------------------------------ workflow tasks
def analyze_repository(llm, metadata_json: str, key_files: dict[str, str] | None = None) -> RepoAnalysis:
    parts = ["Repository metadata and folder tree (JSON):", fit_text(metadata_json, 5000)]
    for name, content in (key_files or {}).items():
        parts += ["", f"--- {name} ---", fit_text(content, 3000)]
    return _structured(
        llm, RepoAnalysis,
        "Describe what this project is, its tech stack, how it is organised, where it starts, "
        "and which areas look risky. Use only the material below.",
        "\n".join(parts),
    )


def review_code(llm, review_prompt: str, file_path: str) -> CodeReview:
    """`review_prompt` is the text produced by the MCP prompt 'review_code'."""
    review = _structured(
        llm, CodeReview,
        "Review the code and report real problems. Do not invent issues; an empty findings "
        "list is fine for good code. Order findings from most to least severe.",
        review_prompt,
    )
    for finding in review.findings:        # this review covers exactly one file
        finding.file = file_path
    return review


def plan_improvements(llm, review: CodeReview) -> ImprovementPlan:
    return _structured(
        llm, ImprovementPlan,
        "Turn these review findings into a short, prioritised list of improvements "
        "(most valuable first, at most 8). Describe each change in words. "
        "Do not write replacement code and do not say anything has been applied.",
        review.model_dump_json(indent=2),
    )


# ------------------------------------------------------------------ plain-text tasks
def explain_code(llm, explain_prompt: str) -> str:
    """`explain_prompt` is the text produced by the MCP prompt 'explain_code'."""
    return _text(llm, "Follow the instructions in the message.", explain_prompt)


def generate_docs(llm, docs_prompt: str) -> str:
    """`docs_prompt` is the text produced by the MCP prompt 'generate_docs'. Returns Markdown."""
    return _text(llm, "Follow the instructions in the message. Answer in Markdown only.", docs_prompt)


def answer_question(llm, question: str, context: str) -> str:
    material = f"Question: {question}\n\nRepository material:\n{context}"
    return _text(
        llm,
        "Answer the question using only the repository material. "
        "Name the files and line numbers you relied on. If the material is not enough, say so.",
        material,
    )
