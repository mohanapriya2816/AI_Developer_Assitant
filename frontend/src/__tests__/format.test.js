import { describe, expect, it } from "vitest";
import { countBySeverity, flaggedLinesFor, flattenFindings, languageBar, safeFileName, stepStates } from "../lib/format.js";

const reviews = [
  { path: "a.py", review: { findings: [
    { severity: "low", title: "l", file: "a.py", line: 9 },
    { severity: "high", title: "h", file: "a.py", line: 3 },
  ] } },
  { path: "b.py", review: { findings: [{ severity: "medium", title: "m", file: "", line: null }] } },
];

describe("format helpers", () => {
  it("sorts findings by severity and fills a missing file from the review", () => {
    const list = flattenFindings(reviews);
    expect(list.map((f) => f.severity)).toEqual(["high", "medium", "low"]);
    expect(list[1].file).toBe("b.py");
  });
  it("counts by severity", () => {
    expect(countBySeverity(reviews)).toEqual({ high: 1, medium: 1, low: 1, total: 3 });
  });
  it("lists flagged lines for one file only", () => {
    expect(flaggedLinesFor({ file_reviews: reviews }, "a.py")).toEqual([3, 9]);
    expect(flaggedLinesFor(null, "a.py")).toEqual([]);
  });
  it("marks progress steps", () => {
    const paused = stepStates("awaiting_approval", ["analysis", "review", "suggestions"]);
    expect(paused.map((s) => s.state)).toEqual(["done", "done", "done", "now", "todo"]);
    expect(stepStates("completed").every((s) => s.state === "done")).toBe(true);
    expect(stepStates("rejected")[4].state).toBe("skipped");
  });
  it("builds a language bar with Other", () => {
    const bar = languageBar({ A: 5, B: 4, C: 3, D: 2, E: 1, F: 1 });
    expect(bar).toHaveLength(5);
    expect(bar[4].name).toBe("Other");
    expect(languageBar({})).toEqual([]);
  });
  it("makes safe file names", () => {
    expect(safeFileName("my app/../x", "md")).toBe("my-app-..-x.md");
    expect(safeFileName("", "md")).toBe("report.md");
  });
});
