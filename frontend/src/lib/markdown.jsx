// A small Markdown renderer for reports and generated README files.
//
// Safety by design: it builds React elements and NEVER uses dangerouslySetInnerHTML, so any
// HTML in the text (<script>, <img onerror=...>) is shown as plain text. Links are only
// made clickable for http, https and mailto addresses.
//
// Supported: headings, paragraphs, bold, italic, inline code, code blocks, links,
// bullet / numbered lists (nested), block quotes, tables, horizontal rules.

const FENCE = /^\s*(```|~~~)\s*([\w+-]*)\s*$/;
const HEADING = /^(#{1,6})\s+(.*?)(?:\s+#+)?\s*$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const LIST_ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const TABLE_SEPARATOR = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const QUOTE = /^\s*>\s?/;

const splitRow = (row) =>
  row.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());

function startsBlock(lines, i) {
  const line = lines[i];
  return (
    FENCE.test(line) || HEADING.test(line) || RULE.test(line) || LIST_ITEM.test(line) || QUOTE.test(line) ||
    (line.includes("|") && i + 1 < lines.length && TABLE_SEPARATOR.test(lines[i + 1]))
  );
}

function buildList(items, pos, depth) {
  const list = { type: "list", ordered: items[pos].ordered, items: [] };
  while (pos < items.length && items[pos].depth >= depth) {
    const item = items[pos];
    if (item.depth > depth) {
      // indented deeper than expected: hang it under the previous item
      const sub = buildList(items, pos, item.depth);
      if (list.items.length === 0) list.items.push({ text: "", children: [] });
      list.items[list.items.length - 1].children.push(sub.list);
      pos = sub.pos;
      continue;
    }
    const node = { text: item.text, children: [] };
    pos += 1;
    if (pos < items.length && items[pos].depth > depth) {
      const sub = buildList(items, pos, items[pos].depth);
      node.children.push(sub.list);
      pos = sub.pos;
    }
    list.items.push(node);
  }
  return { list, pos };
}

export function parseBlocks(text) {
  const lines = String(text ?? "").replace(/\r\n?/g, "\n").split("\n");
  const blocks = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i += 1;
      continue;
    }

    const fence = line.match(FENCE);
    if (fence) {
      const code = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith(fence[1])) {
        code.push(lines[i]);
        i += 1;
      }
      i += 1; // closing fence (or end of text)
      blocks.push({ type: "code", lang: fence[2], text: code.join("\n") });
      continue;
    }

    const heading = line.match(HEADING);
    if (heading) {
      blocks.push({ type: "heading", level: heading[1].length, text: heading[2] });
      i += 1;
      continue;
    }

    if (RULE.test(line)) {
      blocks.push({ type: "hr" });
      i += 1;
      continue;
    }

    if (line.includes("|") && i + 1 < lines.length && TABLE_SEPARATOR.test(lines[i + 1])) {
      const header = splitRow(line);
      const rows = [];
      i += 2;
      while (i < lines.length && lines[i].trim() && lines[i].includes("|")) {
        rows.push(splitRow(lines[i]));
        i += 1;
      }
      blocks.push({ type: "table", header, rows });
      continue;
    }

    if (QUOTE.test(line)) {
      const quoted = [];
      while (i < lines.length && QUOTE.test(lines[i])) {
        quoted.push(lines[i].replace(QUOTE, ""));
        i += 1;
      }
      blocks.push({ type: "quote", text: quoted.join("\n") });
      continue;
    }

    if (LIST_ITEM.test(line)) {
      const items = [];
      while (i < lines.length) {
        const m = lines[i].match(LIST_ITEM);
        if (m) {
          items.push({ depth: Math.floor(m[1].replace(/\t/g, "  ").length / 2), ordered: /\d/.test(m[2]), text: m[3] });
          i += 1;
        } else if (lines[i].trim() && /^\s{2,}\S/.test(lines[i]) && items.length) {
          items[items.length - 1].text += " " + lines[i].trim(); // wrapped item text
          i += 1;
        } else if (!lines[i].trim() && i + 1 < lines.length && LIST_ITEM.test(lines[i + 1])) {
          i += 1; // blank line inside a loose list
        } else {
          break;
        }
      }
      blocks.push(buildList(items, 0, items[0].depth).list);
      continue;
    }

    const paragraph = [line];
    i += 1;
    while (i < lines.length && lines[i].trim() && !startsBlock(lines, i)) {
      paragraph.push(lines[i]);
      i += 1;
    }
    blocks.push({ type: "paragraph", text: paragraph.join("\n") });
  }
  return blocks;
}

// ---------------------------------------------------------------- inline
const SAFE_LINK = /^(https?:|mailto:)/i;

const INLINE_RULES = [
  { re: /`([^`]+)`/, make: (m, key) => <code key={key}>{m[1]}</code> },
  { re: /\*\*([^*]+?)\*\*|__([^_]+?)__/, make: (m, key, rec) => <strong key={key}>{rec(m[1] ?? m[2], key)}</strong> },
  {
    re: /\*([^*\s][^*]*?)\*|(?<![A-Za-z0-9])_([^_\s][^_]*?)_(?![A-Za-z0-9])/,
    make: (m, key, rec) => <em key={key}>{rec(m[1] ?? m[2], key)}</em>,
  },
  {
    re: /\[([^\]]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/,
    make: (m, key, rec) =>
      SAFE_LINK.test(m[2]) ? (
        <a key={key} href={m[2]} target="_blank" rel="noreferrer noopener">
          {rec(m[1], key)}
        </a>
      ) : (
        <span key={key}>{rec(m[1], key)}</span> // unsafe link (javascript: ...): text only
      ),
  },
];

export function renderInline(text, keyBase = "i") {
  const out = [];
  let rest = String(text ?? "");
  let n = 0;
  const rec = (inner, base) => renderInline(inner, `${base}-r`);
  while (rest) {
    let best = null;
    for (const rule of INLINE_RULES) {
      const m = rest.match(rule.re);
      if (m && (best === null || m.index < best.m.index)) best = { m, rule };
    }
    if (!best) {
      out.push(rest);
      break;
    }
    if (best.m.index > 0) out.push(rest.slice(0, best.m.index));
    n += 1;
    out.push(best.rule.make(best.m, `${keyBase}-${n}`, rec));
    rest = rest.slice(best.m.index + best.m[0].length);
  }
  return out;
}

const withBreaks = (text, key) =>
  text.split("\n").flatMap((line, i) => (i === 0 ? renderInline(line, `${key}-${i}`) : [<br key={`${key}-br${i}`} />, ...renderInline(line, `${key}-${i}`)]));

function renderList(list, key) {
  const Tag = list.ordered ? "ol" : "ul";
  return (
    <Tag key={key}>
      {list.items.map((item, i) => (
        <li key={`${key}-${i}`}>
          {renderInline(item.text, `${key}-${i}`)}
          {item.children.map((child, j) => renderList(child, `${key}-${i}-${j}`))}
        </li>
      ))}
    </Tag>
  );
}

function renderBlock(block, key) {
  switch (block.type) {
    case "heading": {
      const Tag = `h${block.level}`;
      return <Tag key={key}>{renderInline(block.text, key)}</Tag>;
    }
    case "paragraph":
      return <p key={key}>{withBreaks(block.text, key)}</p>;
    case "code":
      return (
        <pre key={key}>
          <code>{block.text}</code>
        </pre>
      );
    case "list":
      return renderList(block, key);
    case "quote":
      return <blockquote key={key}>{withBreaks(block.text, key)}</blockquote>;
    case "hr":
      return <hr key={key} />;
    case "table":
      return (
        <table key={key}>
          <thead>
            <tr>{block.header.map((cell, i) => <th key={i}>{renderInline(cell, `${key}-h${i}`)}</th>)}</tr>
          </thead>
          <tbody>
            {block.rows.map((row, r) => (
              <tr key={r}>{row.map((cell, c) => <td key={c}>{renderInline(cell, `${key}-${r}-${c}`)}</td>)}</tr>
            ))}
          </tbody>
        </table>
      );
    default:
      return null;
  }
}

export default function Markdown({ text }) {
  return <div className="md">{parseBlocks(text).map((block, i) => renderBlock(block, `b${i}`))}</div>;
}
