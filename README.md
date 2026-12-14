# AI Developer Assistant

A web dashboard that reads a software project (read-only) and uses an AI model to explain the code,
review it for bugs and quality problems, suggest improvements, and draft a README.

**Built with:** React + Tailwind CSS (frontend) · Python + FastAPI (backend) · official Python **MCP SDK**
(Model Context Protocol) · **LangChain** · **LangGraph** · **Groq** API.

## What it does

| Feature | How |
|---|---|
| Browse a local project or a GitHub repository | File explorer, code viewer with line numbers |
| Ask questions about the code | AI chat; answers list the files they were based on |
| Explain a file | Open a file, click **Explain** |
| Code review | LangGraph workflow: Analysis → Review → Suggestions → **Human approval** → Report |
| Documentation | Generates a README draft you can preview, copy or download |

## Safety rules (by design)

- **Read-only.** There is no code path that writes to or edits your project. The MCP server only exposes read tools, and the API has no write routes.
- **Human approval.** The review pauses and waits for you. Approving only creates a report; nothing in your repository changes.
- **Keys stay on the server.** `GROQ_API_KEY` and the GitHub token live in `backend/.env` and are never sent to the browser or included in API responses.
- **Sandboxed folders.** Only folders inside `ALLOWED_REPO_ROOT` can be opened. `../`, absolute paths and symlink escapes are blocked.
- **No database, no login, no history.** Everything lives in memory and disappears when you restart or refresh.

## Architecture

```
Browser (React, :5173)
   │  /api/*  (Vite dev proxy, so no CORS and no keys in the browser)
   ▼
FastAPI (:8000) ── LangChain + Groq  (explain, chat, review, docs)
   │            └─ LangGraph workflow (pauses for human approval)
   ▼
MCP client ──stdio──► repo-analyzer MCP server (tools, resources, prompts) ──► your project folder
MCP client ──HTTPS──► GitHub MCP server (read tools only)  ──► any GitHub repository you can read
```

See `ARCHITECTURE.md` for the build order and design decisions.

## Prerequisites

- **Python 3.12** (3.13+ may lack prebuilt packages for some dependencies)
- **Node.js 20 or newer** (includes npm)
- A free **Groq API key**: https://console.groq.com/keys
- Optional: a GitHub personal access token with read-only access (only used by the GitHub MCP check)

## Setup (Windows PowerShell)

Run the commands one at a time.

### 1. Backend

```powershell
cd ai-developer-assistant\backend
py -3.12 -m venv .venv312
.\.venv312\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example .env
```

Open `backend\.env` in VS Code and set (no quotes, no spaces around `=`):

```
GROQ_API_KEY=your_key_here
GROQ_MODEL=openai/gpt-oss-120b
ALLOWED_REPO_ROOT=F:\Projects
```

`ALLOWED_REPO_ROOT` is the folder that **contains** your projects (each sub-folder becomes a choice in the dashboard).
`GITHUB_PERSONAL_ACCESS_TOKEN` is optional (needed only for the GitHub tab). Use a fine-grained token with read-only access.

Start the backend:

```powershell
python run.py
```

Use `python run.py`, not `uvicorn ... --reload`: on Windows the reloader breaks the MCP subprocess.
Check http://127.0.0.1:8000/health — the flags should be `true`. (http://127.0.0.1:8000/ itself shows "Not Found"; that is normal. API docs are at `/docs`.)

### 2. Frontend (second terminal)

```powershell
cd ai-developer-assistant\frontend
npm install
npm run dev
```

Open **http://localhost:5173**.

## Using it

1. Pick a project in the left panel, or open the **GitHub** tab and enter `owner/repo` (needs `GITHUB_PERSONAL_ACCESS_TOKEN`). Stats and the language bar appear.
2. Click files in the explorer to read them.
3. **Code review** tab → **Start review** (about a minute) → read the findings → **Approve** or **Reject**.
4. **AI chat** tab → ask about the code, or click **Explain** on an open file.
5. **Documentation** tab → **Generate README** → preview, copy or download.

Findings that point at a line are highlighted in the code viewer when you open that file.

## Tests

```powershell
# backend (from the backend folder, venv active)
pytest

# frontend (from the frontend folder)
npm test
```

Scripts for checking each piece on its own (from `backend`):

```powershell
python scripts\groq_smoke_test.py                     # Groq + LangChain
python scripts\github_smoke_test.py octocat/Hello-World   # GitHub MCP (needs token)
python scripts\workflow_demo.py F:\Projects\demo-app  # workflow in the terminal
```

## Project layout

```
backend/app/
  api/           FastAPI routes (thin)
  services/      logic behind the routes
  mcp_server/    read-only MCP server: tools, resources, prompts
  mcp_client/    MCP client (local stdio + GitHub remote)
  llm/           Groq client and LangChain chains
  agents/        LangGraph review workflow
  schemas/       Pydantic models for structured AI output
backend/tests/, backend/scripts/
frontend/src/    React app: components/, lib/ (helpers + safe Markdown renderer), api.js
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `requirements.txt` not found | You are in the wrong folder. `cd` into `backend` first. |
| Package install fails or crashes on import | Use Python 3.12 and a fresh venv. |
| Health shows `groq_configured: false` | `.env` is in the wrong folder, was saved as `.env.txt`, or has the placeholder key. It must be `backend\.env`. Restart after editing. |
| Groq `model_not_found` | Models get retired. Set `GROQ_MODEL` to a current model from the Groq docs. |
| GitHub: "Could not read owner/repo" | Check the spelling, and that the token has read access to that repository (private repos need it). |
| Port 8000 already in use | `Get-NetTCPConnection -LocalPort 8000 -State Listen \| ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }` |
| Dashboard stays on "Connecting…" | Backend not running, or the folder is huge. Virtual-env and `node_modules` folders are skipped automatically. |
| Project list empty or warning shown | Set `ALLOWED_REPO_ROOT` to the folder containing your projects, then restart the backend. |
| Groq rate-limit error | The free tier has per-minute limits. Wait a minute and retry. |

## Limitations

- GitHub repositories are read-only and read through GitHub's MCP server. Code-line counts are not shown for them ("n/a"), and chat search looks at a few files per question.
- Large files and big projects are truncated before being sent to the AI to respect free-tier limits, so reviews cover the most relevant files, not every line.
- AI output can be wrong. Treat findings as suggestions to verify.
- Review state is in memory (max 50 recent reviews) and is lost on restart.
