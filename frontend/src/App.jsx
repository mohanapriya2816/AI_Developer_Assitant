import { useEffect, useRef, useState } from "react";
import * as api from "./api.js";
import { errorMessage, flaggedLinesFor, safeFileName } from "./lib/format.js";
import { downloadText } from "./lib/download.js";
import Header from "./components/Header.jsx";
import RepoPanel from "./components/RepoPanel.jsx";
import FileExplorer from "./components/FileExplorer.jsx";
import CodeViewer from "./components/CodeViewer.jsx";
import ChatPanel from "./components/ChatPanel.jsx";
import ReviewPanel from "./components/ReviewPanel.jsx";
import DocsPanel from "./components/DocsPanel.jsx";
import { ErrorBanner, Tabs } from "./components/ui.jsx";

const TABS = [
  { id: "review", label: "Code review" },
  { id: "chat", label: "AI chat" },
  { id: "docs", label: "Documentation" },
];

// Nothing is saved: all of this lives in React state and disappears on refresh (by design).
export default function App() {
  const [health, setHealth] = useState(null);
  const [backendError, setBackendError] = useState(false);
  const [projects, setProjects] = useState([]);
  const [rootConfigured, setRootConfigured] = useState(true);

  const [repo, setRepo] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [summary, setSummary] = useState(null);
  const [tree, setTree] = useState({});
  const [expanded, setExpanded] = useState({});
  const [loadingDir, setLoadingDir] = useState(null);
  const [file, setFile] = useState(null);
  const [fileLoading, setFileLoading] = useState(false);
  const [fileError, setFileError] = useState("");
  const [explaining, setExplaining] = useState(false);

  const [tab, setTab] = useState("review");
  const [messages, setMessages] = useState([]);
  const [chatBusy, setChatBusy] = useState(false);
  const [review, setReview] = useState(null);
  const [reviewRunning, setReviewRunning] = useState(false);
  const [deciding, setDeciding] = useState(false);
  const [docs, setDocs] = useState("");
  const [docsBusy, setDocsBusy] = useState(false);
  const [notice, setNotice] = useState("");

  // Bumped whenever another project is chosen, so late answers for the old project are ignored.
  const session = useRef(0);

  useEffect(() => {
    api.getHealth().then(setHealth).catch(() => setBackendError(true));
    api
      .getProjects()
      .then((data) => {
        setProjects(data.projects || []);
        setRootConfigured(data.root_configured !== false);
      })
      .catch((e) => setNotice(errorMessage(e)));
  }, []);

  const selectRepo = async (path) => {
    session.current += 1;
    const mine = session.current;
    setRepo(path);
    setConnecting(true);
    setNotice("");
    setSummary(null);
    setTree({});
    setExpanded({});
    setFile(null);
    setFileError("");
    setMessages([]);
    setReview(null);
    setDocs("");
    try {
      const [sum, root] = await Promise.all([api.getSummary(path), api.listFiles(path, ".")]);
      if (mine !== session.current) return;
      setSummary(sum);
      setTree({ ".": root.entries });
    } catch (e) {
      if (mine === session.current) setNotice(errorMessage(e));
    } finally {
      if (mine === session.current) setConnecting(false);
    }
  };

  const toggleDir = async (dir) => {
    const open = !expanded[dir];
    setExpanded((prev) => ({ ...prev, [dir]: open }));
    if (open && !tree[dir]) {
      const mine = session.current;
      setLoadingDir(dir);
      try {
        const data = await api.listFiles(repo, dir);
        if (mine === session.current) setTree((prev) => ({ ...prev, [dir]: data.entries }));
      } catch (e) {
        if (mine === session.current) setNotice(errorMessage(e));
      } finally {
        if (mine === session.current) setLoadingDir(null);
      }
    }
  };

  const openFile = async (path) => {
    const mine = session.current;
    setFileLoading(true);
    setFileError("");
    try {
      const data = await api.readFile(repo, path);
      if (mine === session.current) setFile(data);
    } catch (e) {
      if (mine === session.current) {
        setFile(null);
        setFileError(errorMessage(e));
      }
    } finally {
      if (mine === session.current) setFileLoading(false);
    }
  };

  const send = async (question) => {
    const mine = session.current;
    setMessages((m) => [...m, { role: "user", text: question }]);
    setChatBusy(true);
    try {
      const data = await api.askChat(repo, question);
      if (mine === session.current) setMessages((m) => [...m, { role: "assistant", text: data.answer, sources: data.sources }]);
    } catch (e) {
      if (mine === session.current) setMessages((m) => [...m, { role: "assistant", text: errorMessage(e), error: true }]);
    } finally {
      if (mine === session.current) setChatBusy(false);
    }
  };

  const explain = async () => {
    if (!file) return;
    const mine = session.current;
    setTab("chat");
    setMessages((m) => [...m, { role: "user", text: `Explain ${file.path}` }]);
    setExplaining(true);
    try {
      const data = await api.explainFile(repo, file.path);
      if (mine === session.current) setMessages((m) => [...m, { role: "assistant", text: data.explanation, sources: [file.path] }]);
    } catch (e) {
      if (mine === session.current) setMessages((m) => [...m, { role: "assistant", text: errorMessage(e), error: true }]);
    } finally {
      if (mine === session.current) setExplaining(false);
    }
  };

  const startReview = async () => {
    const mine = session.current;
    setReviewRunning(true);
    setReview(null);
    setNotice("");
    try {
      const data = await api.startReview(repo);
      if (mine === session.current) setReview(data);
    } catch (e) {
      if (mine === session.current) setNotice(errorMessage(e));
    } finally {
      if (mine === session.current) setReviewRunning(false);
    }
  };

  const decide = async (approved, note) => {
    const mine = session.current;
    setDeciding(true);
    setNotice("");
    try {
      const data = await api.decideReview(review.thread_id, approved, note);
      if (mine === session.current) setReview(data);
    } catch (e) {
      if (mine === session.current) setNotice(errorMessage(e));
    } finally {
      if (mine === session.current) setDeciding(false);
    }
  };

  const generateDocs = async () => {
    const mine = session.current;
    setDocsBusy(true);
    setNotice("");
    try {
      const data = await api.makeDocs(repo);
      if (mine === session.current) setDocs(data.markdown);
    } catch (e) {
      if (mine === session.current) setNotice(errorMessage(e));
    } finally {
      if (mine === session.current) setDocsBusy(false);
    }
  };

  const name = (summary && summary.name) || "project";
  const none = !repo || !summary;

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-slate-200 lg:h-screen">
      <Header health={health} backendError={backendError} />
      {notice && (
        <div className="px-4 pt-3">
          <ErrorBanner message={notice} onDismiss={() => setNotice("")} />
        </div>
      )}
      <main className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[280px_minmax(0,1fr)_380px]">
        <aside className="overflow-auto border-b border-line bg-panel lg:border-b-0 lg:border-r">
          <RepoPanel
            projects={projects}
            rootConfigured={rootConfigured}
            githubConfigured={Boolean(health && health.github_configured)}
            selectedPath={repo}
            summary={summary}
            connecting={connecting}
            onSelect={selectRepo}
            onConnectGitHub={(text) => selectRepo(`github:${text}`)}
          />
        </aside>

        <section className="flex min-h-[28rem] min-w-0 flex-col lg:min-h-0">
          <Tabs tabs={TABS} active={tab} onChange={setTab} />
          <div className="min-h-0 flex-1 overflow-auto">
            {tab === "review" && (
              <ReviewPanel
                review={review}
                running={reviewRunning}
                deciding={deciding}
                disabled={none}
                onStart={startReview}
                onDecide={decide}
                onOpenFile={openFile}
                onDownload={() => downloadText(safeFileName(`${name}-review`, "md"), review.report)}
              />
            )}
            {tab === "chat" && <ChatPanel messages={messages} busy={chatBusy || explaining} disabled={none} onSend={send} />}
            {tab === "docs" && (
              <DocsPanel
                markdown={docs}
                busy={docsBusy}
                disabled={none}
                onGenerate={generateDocs}
                onDownload={() => downloadText(safeFileName(`${name}-README`, "md"), docs)}
              />
            )}
          </div>
        </section>

        <aside className="flex min-h-0 flex-col border-t border-line bg-panel lg:border-l lg:border-t-0">
          <div className="max-h-72 overflow-auto border-b border-line">
            <FileExplorer
              tree={tree}
              expanded={expanded}
              selectedPath={file && file.path}
              loadingDir={loadingDir}
              onToggleDir={toggleDir}
              onOpenFile={openFile}
            />
          </div>
          <CodeViewer
            file={file}
            loading={fileLoading}
            error={fileError}
            flagged={flaggedLinesFor(review, file && file.path)}
            explaining={explaining}
            onExplain={explain}
          />
        </aside>
      </main>
    </div>
  );
}
