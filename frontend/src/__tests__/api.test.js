import { describe, expect, it } from "vitest";
import { ApiError, askChat, decideReview, getHealth, listFiles, readFile } from "../api.js";

function fakeFetch(status, body, seen) {
  globalThis.fetch = async (url, options) => {
    seen.url = url;
    seen.options = options;
    return { ok: status >= 200 && status < 300, status, json: async () => body };
  };
}

describe("api", () => {
  it("returns parsed JSON on success", async () => {
    const seen = {};
    fakeFetch(200, { status: "ok" }, seen);
    expect(await getHealth()).toEqual({ status: "ok" });
    expect(seen.url).toBe("/health");
  });

  it("uses a string detail as the error message", async () => {
    fakeFetch(403, { detail: "Folder not allowed" }, {});
    let error = null;
    try { await listFiles("F:\\x", "."); } catch (e) { error = e; }
    expect(error instanceof ApiError).toBe(true);
    expect(error.message).toBe("Folder not allowed");
    expect(error.status).toBe(403);
  });

  it("explains validation errors (list detail)", async () => {
    fakeFetch(422, { detail: [{ msg: "String should have at least 1 character" }] }, {});
    let error = null;
    try { await askChat("r", ""); } catch (e) { error = e; }
    expect(error.message).toContain("Invalid request");
  });

  it("falls back to a generic message when the body is not JSON", async () => {
    globalThis.fetch = async () => ({ ok: false, status: 500, json: async () => { throw new Error("x"); } });
    let error = null;
    try { await getHealth(); } catch (e) { error = e; }
    expect(error.message).toContain("500");
  });

  it("reports an unreachable backend with status 0", async () => {
    globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };
    let error = null;
    try { await getHealth(); } catch (e) { error = e; }
    expect(error.status).toBe(0);
    expect(error.message).toContain("python run.py");
  });

  it("encodes Windows paths in query strings", async () => {
    const seen = {};
    fakeFetch(200, {}, seen);
    await readFile("F:\\Projects\\demo app", "src/a b.py");
    expect(seen.url).toContain("repo=F%3A%5CProjects%5Cdemo+app");
    expect(seen.url).toContain("path=src%2Fa+b.py");
  });

  it("POSTs JSON bodies with a content type", async () => {
    const seen = {};
    fakeFetch(200, {}, seen);
    await decideReview("abc", true, "ok");
    expect(seen.url).toBe("/api/review/abc/decision");
    expect(seen.options.method).toBe("POST");
    expect(seen.options.headers["Content-Type"]).toBe("application/json");
    expect(JSON.parse(seen.options.body)).toEqual({ approved: true, note: "ok" });
  });
});
