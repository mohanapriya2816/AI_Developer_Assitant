import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import Header from "../components/Header.jsx";
import RepoPanel from "../components/RepoPanel.jsx";
import FileExplorer from "../components/FileExplorer.jsx";
import CodeViewer from "../components/CodeViewer.jsx";
import ChatPanel from "../components/ChatPanel.jsx";
import ReviewPanel from "../components/ReviewPanel.jsx";
import DocsPanel from "../components/DocsPanel.jsx";

const noop = () => {};
const finding = { severity: "high", title: "Hard-coded password", file: "app.py", line: 2, explanation: "Bad.", suggestion: "Use env." };
const baseReview = {
  thread_id: "t", status: "awaiting_approval", steps: ["analysis", "review", "suggestions"],
  analysis: { purpose: "A demo", tech_stack: ["Python"], architecture: "", entry_points: [], risks: [] },
  file_reviews: [{ path: "app.py", review: { findings: [finding] } }], review_errors: [],
  plan: { improvements: [{ title: "Move secrets", rationale: "Safer", files: [], effort: "small" }] },
};

describe("Header", () => {
  it("shows offline, connecting and ready states", () => {
    expect(renderToStaticMarkup(<Header health={null} backendError />)).toContain("Backend offline");
    expect(renderToStaticMarkup(<Header health={null} backendError={false} />)).toContain("Connecting");
    const ok = renderToStaticMarkup(<Header health={{ groq_configured: true, groq_model: "m1", github_configured: false }} />);
    expect(ok).toContain("Groq · m1");
    expect(ok).toContain("read-only");
  });
  it("warns when the Groq key is missing", () => {
    expect(renderToStaticMarkup(<Header health={{ groq_configured: false }} />)).toContain("Groq key missing");
  });
});

describe("RepoPanel", () => {
  it("tells the user to set ALLOWED_REPO_ROOT", () => {
    const out = renderToStaticMarkup(<RepoPanel projects={[]} rootConfigured={false} onSelect={noop} />);
    expect(out).toContain("ALLOWED_REPO_ROOT");
  });
  it("lists projects and shows stats", () => {
    const summary = { total_files: 3, total_code_lines: 1200, git_branch: "main", languages: { Python: 3 }, key_files: ["app.py"] };
    const out = renderToStaticMarkup(
      <RepoPanel projects={[{ name: "demo-app", path: "F:\\P\\demo-app" }]} rootConfigured selectedPath="" summary={summary} onSelect={noop} />,
    );
    expect(out).toContain("demo-app");
    expect(out).toContain("1,200");
    expect(out).toContain("main");
    expect(out).toContain("GitHub");
    expect(out.includes("(soon)")).toBe(false);
  });
  it("shows n/a when the code-line count is unknown (GitHub repositories)", () => {
    const summary = { total_files: 3, total_code_lines: null, git_branch: null, languages: { Python: 3 }, key_files: [] };
    const out = renderToStaticMarkup(<RepoPanel projects={[]} rootConfigured summary={summary} onSelect={noop} />);
    expect(out).toContain("n/a");
  });
});

describe("FileExplorer", () => {
  it("shows folders and files, children only when expanded", () => {
    const tree = { ".": [{ name: "src", type: "dir", path: "src" }, { name: "app.py", type: "file", path: "app.py" }], src: [{ name: "x.py", type: "file", path: "src/x.py" }] };
    const closed = renderToStaticMarkup(<FileExplorer tree={tree} expanded={{}} onToggleDir={noop} onOpenFile={noop} />);
    expect(closed).toContain("src/");
    expect(closed).toContain("app.py");
    expect(closed.includes("x.py")).toBe(false);
    const open = renderToStaticMarkup(<FileExplorer tree={tree} expanded={{ src: true }} onToggleDir={noop} onOpenFile={noop} />);
    expect(open).toContain("x.py");
  });
  it("shows a hint before connecting", () => {
    expect(renderToStaticMarkup(<FileExplorer tree={{}} expanded={{}} />)).toContain("Connect to a project");
  });
});

describe("CodeViewer", () => {
  it("shows line numbers and highlights flagged lines", () => {
    const out = renderToStaticMarkup(<CodeViewer file={{ path: "app.py", content: "a\nb\nc" }} flagged={[2]} onExplain={noop} />);
    expect(out).toContain("app.py");
    expect(out).toContain('data-flagged="true"');
    expect(out).toContain("read-only");
  });
  it("escapes code that looks like HTML", () => {
    const out = renderToStaticMarkup(<CodeViewer file={{ path: "x.html", content: "<script>alert(1)</script>" }} />);
    expect(out.includes("<script>")).toBe(false);
    expect(out).toContain("&lt;script&gt;");
  });
  it("shows an empty hint", () => {
    expect(renderToStaticMarkup(<CodeViewer file={null} />)).toContain("Choose a file");
  });
});

describe("ChatPanel", () => {
  it("shows suggestions when empty and disables input when not connected", () => {
    expect(renderToStaticMarkup(<ChatPanel messages={[]} onSend={noop} />)).toContain("What does this project do?");
    expect(renderToStaticMarkup(<ChatPanel messages={[]} disabled onSend={noop} />)).toContain("Connect to a project first");
  });
  it("renders messages with source chips and never as HTML", () => {
    const out = renderToStaticMarkup(
      <ChatPanel messages={[{ role: "user", text: "<b>hi</b>" }, { role: "assistant", text: "ok", sources: ["app.py"] }]} onSend={noop} />,
    );
    expect(out).toContain("&lt;b&gt;hi&lt;/b&gt;");
    expect(out).toContain("app.py");
  });
});

describe("ReviewPanel", () => {
  it("shows the start state", () => {
    expect(renderToStaticMarkup(<ReviewPanel review={null} onStart={noop} />)).toContain("Start review");
  });
  it("asks for approval and promises nothing was changed", () => {
    const out = renderToStaticMarkup(<ReviewPanel review={baseReview} onStart={noop} onDecide={noop} onOpenFile={noop} />);
    expect(out).toContain("Hard-coded password");
    expect(out).toContain("app.py:2");
    expect(out).toContain("Move secrets");
    expect(out).toContain("Approve &amp; create report");
    expect(out).toContain("Nothing has been changed in your repository");
  });
  it("shows the rejected message", () => {
    const out = renderToStaticMarkup(<ReviewPanel review={{ ...baseReview, status: "rejected" }} onStart={noop} />);
    expect(out).toContain("Rejected");
    expect(out.includes("Approve &amp;")).toBe(false);
  });
  it("renders the final report safely", () => {
    const report = "# Report\n\n<script>alert(1)</script>\n\n[x](javascript:alert(1))";
    const out = renderToStaticMarkup(<ReviewPanel review={{ ...baseReview, status: "completed", steps: [], report }} onStart={noop} onDownload={noop} />);
    expect(out).toContain("<h1>Report</h1>");
    expect(out.includes("<script>")).toBe(false);
    expect(out.includes('href="javascript')).toBe(false);
    expect(out).toContain("Download .md");
  });
});

describe("DocsPanel", () => {
  it("shows generate button, then preview of the markdown", () => {
    expect(renderToStaticMarkup(<DocsPanel markdown="" onGenerate={noop} />)).toContain("Generate README");
    const out = renderToStaticMarkup(<DocsPanel markdown={"# Demo\n\ntext"} onGenerate={noop} onDownload={noop} />);
    expect(out).toContain("<h1>Demo</h1>");
    expect(out).toContain("Regenerate");
    expect(out).toContain("Nothing is written to your project folder");
  });
});
