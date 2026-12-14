function Entries({ dir, depth, tree, expanded, selectedPath, loadingDir, onToggleDir, onOpenFile }) {
  const entries = tree[dir];
  if (!entries) return null;
  return (
    <ul>
      {entries.map((entry) => {
        const pad = { paddingLeft: 8 + depth * 14 };
        if (entry.type === "dir") {
          const open = Boolean(expanded[entry.path]);
          return (
            <li key={entry.path}>
              <button
                type="button"
                onClick={() => onToggleDir(entry.path)}
                style={pad}
                className="flex w-full items-center gap-1 rounded py-0.5 pr-2 text-left hover:bg-panel2"
              >
                <span className="w-3 text-mute" aria-hidden="true">{open ? "▾" : "▸"}</span>
                {entry.name}/
                {loadingDir === entry.path && <span className="ml-1 text-xs text-mute">…</span>}
              </button>
              {open && (
                <Entries
                  dir={entry.path}
                  depth={depth + 1}
                  tree={tree}
                  expanded={expanded}
                  selectedPath={selectedPath}
                  loadingDir={loadingDir}
                  onToggleDir={onToggleDir}
                  onOpenFile={onOpenFile}
                />
              )}
            </li>
          );
        }
        const selected = selectedPath === entry.path;
        return (
          <li key={entry.path}>
            <button
              type="button"
              onClick={() => onOpenFile(entry.path)}
              style={{ paddingLeft: 8 + depth * 14 + 16 }}
              aria-current={selected ? "true" : undefined}
              className={
                "block w-full truncate rounded py-0.5 pr-2 text-left hover:bg-panel2 " +
                (selected ? "bg-panel2 text-slate-100" : "text-slate-300")
              }
            >
              {entry.name}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

export default function FileExplorer({ tree, expanded, selectedPath, loadingDir, onToggleDir, onOpenFile }) {
  const root = tree["."];
  return (
    <section aria-label="Project files" className="p-3 font-mono text-[13px]">
      <h2 className="mb-2 px-2 font-sans text-xs font-semibold uppercase tracking-wider text-mute">Files</h2>
      {!root ? (
        <p className="px-2 font-sans text-sm text-mute">Connect to a project to see its files.</p>
      ) : root.length === 0 ? (
        <p className="px-2 font-sans text-sm text-mute">This folder is empty.</p>
      ) : (
        <Entries
          dir="."
          depth={0}
          tree={tree}
          expanded={expanded}
          selectedPath={selectedPath}
          loadingDir={loadingDir}
          onToggleDir={onToggleDir}
          onOpenFile={onOpenFile}
        />
      )}
    </section>
  );
}
