"""Live check of Groq + LangChain structured output. Run from the backend folder:

    python scripts/groq_smoke_test.py

It sends a tiny piece of buggy code to Groq through LangChain, asks for a structured
code review, and prints the result. Your API key is read from backend/.env and is
never printed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings                          # noqa: E402
from app.llm.chains import LLMError, explain_code, review_code   # noqa: E402
from app.llm.groq_client import LLMConfigError, get_llm      # noqa: E402

SNIPPET = """File: demo.py
```
1: def divide(a, b):
2:     return a / b
3:
4: def read_user(users, name):
5:     for u in users:
6:         if u["name"] == name:
7:             return u["email"]
```"""


def main() -> None:
    try:
        llm = get_llm()
    except LLMConfigError as exc:
        sys.exit(f"{exc}. Add your key to backend/.env first.")

    print(f"Model: {get_settings().groq_model}\n")
    try:
        print("1) Structured code review")
        review = review_code(llm, "Review this file for bugs and quality problems.\n\n" + SNIPPET, "demo.py")
        print(f"   quality: {review.overall_quality}")
        print(f"   summary: {review.summary}")
        for f in review.findings:
            print(f"   [{f.severity.upper()}] line {f.line}: {f.title}")
            print(f"        fix: {f.suggestion}")

        print("\n2) Plain-text explanation")
        print("   " + explain_code(llm, "Explain in two sentences what divide() does.\n\n" + SNIPPET))
    except LLMError as exc:
        sys.exit(f"\nGroq call failed: {exc}")
    print("\nOK: Groq + LangChain structured output works.")


if __name__ == "__main__":
    main()
