# AI Developer Assistant: Architecture

## Big picture

```
React + Tailwind (browser)
        |  HTTP / JSON  (no API keys here)
        v
FastAPI backend (Python)
   |-- LangGraph workflow  (coordinates the steps)
   |-- LangChain + Groq    (LLM calls, structured outputs)
   |-- MCP client          (official Python MCP SDK)
            |-- Filesystem MCP server  (local repos, read-only)
            |-- GitHub MCP server      (GitHub repos, read-only)
```

## Folder structure

```
ai-developer-assistant/
  .env.example
  .gitignore
  ARCHITECTURE.md
  README.md                      (written in the final step)
  backend/
    requirements.txt
    app/
      main.py                    FastAPI entry point
      config.py                  reads environment variables
      api/                       HTTP routes
      mcp_client/                MCP client: tools, resources, prompts
      agents/                    LangGraph workflow + nodes
      llm/                       LangChain + Groq setup
      schemas/                   Pydantic models (structured outputs)
    tests/                       one test file per module
  frontend/                      React + Tailwind dashboard
```

## Build order (each step is tested before the next)

1. Architecture and folders (this step)
2. Backend skeleton: config + FastAPI health check
3. MCP client: connect to Filesystem MCP, list/read/search files
4. MCP resources and prompts
5. GitHub MCP integration
6. LangChain + Groq with structured outputs
7. LangGraph workflow: Analysis -> Review -> Suggestions -> Human Approval -> Report
8. FastAPI routes tying it all together
9. React + Tailwind dashboard
10. README and final end-to-end test

## Key decisions

- **MCP lives only in the backend.** The browser never talks to MCP or Groq, so keys stay server-side.
- **Read-only by design.** Only read/search tools are exposed to the agent; no write tools are ever registered.
- **Human approval** uses a LangGraph interrupt: the graph pauses after suggestions and resumes only when the user approves or rejects in the UI.
- **No database.** Workflow state is held in memory only for the current run; nothing is persisted.
- **Path safety.** The Filesystem MCP server is started with a single allowed root directory.
