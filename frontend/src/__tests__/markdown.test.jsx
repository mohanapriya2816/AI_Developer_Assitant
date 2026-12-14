import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import Markdown, { parseBlocks, renderInline } from "../lib/markdown.jsx";

const html = (text) => renderToStaticMarkup(<Markdown text={text} />);
const inline = (text) => renderToStaticMarkup(<span>{renderInline(text)}</span>);

describe("markdown blocks", () => {
  it("renders headings, paragraphs and soft line breaks", () => {
    const out = html("# Title\n\nFirst line\nSecond line\n\n### Small");
    expect(out).toContain("<h1>Title</h1>");
    expect(out).toContain("<p>First line<br/>Second line</p>");
    expect(out).toContain("<h3>Small</h3>");
  });

  it("keeps a trailing # that is part of the heading text", () => {
    expect(html("## Learn C#")).toContain("<h2>Learn C#</h2>");
    expect(html("## Closed heading ##")).toContain("<h2>Closed heading</h2>");
  });

  it("renders code fences without interpreting their content", () => {
    const out = html("```python\nx = 1 < 2\n**not bold**\n```");
    expect(out).toContain("<pre><code>x = 1 &lt; 2\n**not bold**</code></pre>");
  });

  it("handles an unclosed code fence without crashing", () => {
    expect(html("```\nstill code")).toContain("still code");
  });

  it("renders bullet and numbered lists", () => {
    expect(html("- one\n- two")).toContain("<ul><li>one</li><li>two</li></ul>");
    expect(html("1. first\n2. second")).toContain("<ol><li>first</li><li>second</li></ol>");
  });

  it("nests bullets under a numbered item (the report layout)", () => {
    const out = html("1. **Validate input** (effort: small)\n   - Why: avoid crashes\n   - Files: `a.py`\n2. Add tests");
    expect(out).toContain("<ol><li><strong>Validate input</strong> (effort: small)<ul><li>Why: avoid crashes</li>");
    expect(out).toContain("<code>a.py</code></li></ul></li><li>Add tests</li></ol>");
  });

  it("renders tables", () => {
    const out = html("| Name | Qty |\n|------|-----|\n| apple | 3 |\n| pear | 5 |");
    expect(out).toContain("<th>Name</th><th>Qty</th>");
    expect(out).toContain("<td>apple</td><td>3</td>");
    expect(out).toContain("<td>pear</td><td>5</td>");
  });

  it("renders block quotes and horizontal rules", () => {
    expect(html("> a quote")).toContain("<blockquote>a quote</blockquote>");
    expect(html("above\n\n---\n\nbelow")).toContain("<hr/>");
  });

  it("returns nothing for empty or missing text", () => {
    expect(parseBlocks("")).toEqual([]);
    expect(parseBlocks(null)).toEqual([]);
    expect(parseBlocks(undefined)).toEqual([]);
  });

  it("handles Windows line endings", () => {
    expect(html("# A\r\n\r\ntext")).toContain("<p>text</p>");
  });
});

describe("markdown inline", () => {
  it("renders bold, italic and code", () => {
    expect(inline("**bold** and *it* and `code`")).toBe(
      "<span><strong>bold</strong> and <em>it</em> and <code>code</code></span>",
    );
  });

  it("does not treat snake_case or multiplication as emphasis", () => {
    expect(inline("read_file and write_file")).toBe("<span>read_file and write_file</span>");
    expect(inline("2 * 3 * 4")).toBe("<span>2 * 3 * 4</span>");
  });

  it("does not format inside inline code", () => {
    expect(inline("`**x**`")).toBe("<span><code>**x**</code></span>");
  });

  it("renders safe links and opens them safely", () => {
    const out = inline("[docs](https://example.com/a?b=1)");
    expect(out).toContain('href="https://example.com/a?b=1"');
    expect(out).toContain('rel="noreferrer noopener"');
    expect(out).toContain('target="_blank"');
  });
});

describe("markdown safety (text written by an AI must never run)", () => {
  it("shows HTML as plain text", () => {
    const out = html("<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>");
    expect(out).not.toContain("<script>");
    expect(out).not.toContain("<img");
    expect(out).toContain("&lt;script&gt;alert(1)&lt;/script&gt;");
  });

  it("never creates a link for javascript: or data: addresses", () => {
    for (const bad of ["javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html;base64,AAAA", "vbscript:x"]) {
      const out = inline(`[click me](${bad})`);
      expect(out).not.toContain("<a");
      expect(out).not.toContain("href");
      expect(out).toContain("click me");
    }
  });

  it("escapes HTML inside code, headings, tables and list items", () => {
    const out = html("# <b>x</b>\n\n- <i>y</i>\n\n| <u>h</u> |\n|---|\n| <s>c</s> |\n\n`<em>z</em>`");
    for (const tag of ["<b>", "<i>", "<u>", "<s>", "<em>"]) expect(out).not.toContain(tag);
  });

  it("does not let quotes in link text break out of attributes", () => {
    const out = inline('[x](https://e.com/"onmouseover="alert(1))');
    expect(out).not.toContain("onmouseover=\"alert");
  });
});
