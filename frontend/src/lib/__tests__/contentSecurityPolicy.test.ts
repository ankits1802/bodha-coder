import { describe, expect, it } from "vitest";
import { contentSecurityPolicy, createNonce } from "@/lib/contentSecurityPolicy";

const NONCE = "q1w2e3r4t5y6u7i8o9p0Aa==";

function directive(policy: string, name: string): string | undefined {
  return policy.split("; ").find((entry) => entry.startsWith(`${name} `));
}

describe("contentSecurityPolicy", () => {
  it("lets only the request's nonce start scripts in production", () => {
    expect(contentSecurityPolicy({ nonce: NONCE, development: false })).toBe(
      "default-src 'self'; " +
        "script-src 'self' 'nonce-q1w2e3r4t5y6u7i8o9p0Aa==' 'strict-dynamic' https://apis.google.com https://accounts.google.com/gsi/client; " +
        "worker-src 'self'; " +
        "style-src 'self' 'unsafe-inline'; " +
        "img-src 'self' data: blob:; " +
        "font-src 'self' data:; " +
        "frame-src 'self' https://docs.google.com https://accounts.google.com/gsi/; " +
        "connect-src 'self' https://www.googleapis.com https://accounts.google.com/gsi/; " +
        "frame-ancestors 'none'; " +
        "base-uri 'self'; " +
        "form-action 'self'; " +
        "object-src 'none'; " +
        "upgrade-insecure-requests",
    );
  });

  it("adds eval and the dev server's connections in development and keeps plain http", () => {
    expect(contentSecurityPolicy({ nonce: NONCE, development: true })).toBe(
      "default-src 'self'; " +
        "script-src 'self' 'nonce-q1w2e3r4t5y6u7i8o9p0Aa==' 'strict-dynamic' https://apis.google.com https://accounts.google.com/gsi/client 'unsafe-eval'; " +
        "worker-src 'self'; " +
        "style-src 'self' 'unsafe-inline'; " +
        "img-src 'self' data: blob:; " +
        "font-src 'self' data:; " +
        "frame-src 'self' https://docs.google.com https://accounts.google.com/gsi/; " +
        "connect-src 'self' https://www.googleapis.com https://accounts.google.com/gsi/ ws: http://localhost:*; " +
        "frame-ancestors 'none'; " +
        "base-uri 'self'; " +
        "form-action 'self'; " +
        "object-src 'none'",
    );
  });

  it.each([false, true])("never allows inline scripts (development %s)", (development) => {
    const scripts = directive(contentSecurityPolicy({ nonce: NONCE, development }), "script-src");
    expect(scripts).toBeDefined();
    expect(scripts).not.toContain("'unsafe-inline'");
  });

  it.each([false, true])("starts the PDF worker only from this origin or a blob and never compiles WebAssembly (development %s)", (development) => {
    const policy = contentSecurityPolicy({ nonce: NONCE, development });
    expect(directive(policy, "worker-src")).toBe("worker-src 'self'");
    expect(policy).not.toContain("wasm-unsafe-eval");
    expect(policy).not.toContain("unsafe-hashes");
  });

  it.each(["", "abc' 'unsafe-inline", "abc; script-src *", "a b"])("refuses the nonce %j", (nonce) => {
    expect(() => contentSecurityPolicy({ nonce, development: false })).toThrow("is not base64");
  });
});

describe("contentSecurityPolicy for Google Drive", () => {
  it("frames only the Picker on docs.google.com and Google sign-in, and never a wildcard", () => {
    const policy = contentSecurityPolicy({ nonce: NONCE, development: false });
    expect(directive(policy, "frame-src")).toBe("frame-src 'self' https://docs.google.com https://accounts.google.com/gsi/");
    expect(policy).not.toMatch(/\*\.google/);
    expect(policy).not.toContain("googleusercontent");
  });

  it("lets downloads reach the Drive API host and leaves images to this site", () => {
    const policy = contentSecurityPolicy({ nonce: NONCE, development: false });
    expect(directive(policy, "connect-src")).toBe("connect-src 'self' https://www.googleapis.com https://accounts.google.com/gsi/");
    expect(directive(policy, "img-src")).toBe("img-src 'self' data: blob:");
  });
});

describe("contentSecurityPolicy with error reports", () => {
  it("lets the page reach the Sentry ingest host and nothing else new", () => {
    const policy = contentSecurityPolicy({ nonce: NONCE, development: false, reportOrigin: "https://o1.ingest.us.sentry.io" });
    expect(directive(policy, "connect-src")).toBe("connect-src 'self' https://www.googleapis.com https://accounts.google.com/gsi/ https://o1.ingest.us.sentry.io");
    expect(directive(policy, "script-src")).toBe("script-src 'self' 'nonce-q1w2e3r4t5y6u7i8o9p0Aa==' 'strict-dynamic' https://apis.google.com https://accounts.google.com/gsi/client");
  });

  it.each(["http://o1.ingest.us.sentry.io", "https://o1.ingest.us.sentry.io; script-src *", "*"])("refuses the report origin %j", (reportOrigin) => {
    expect(() => contentSecurityPolicy({ nonce: NONCE, development: false, reportOrigin })).toThrow("is not an https origin");
  });
});

describe("createNonce", () => {
  it("encodes sixteen random bytes as base64", () => {
    expect(createNonce()).toMatch(/^[A-Za-z0-9+/]{22}==$/);
  });

  it("is different on every call", () => {
    const nonces = new Set(Array.from({ length: 64 }, () => createNonce()));
    expect(nonces.size).toBe(64);
  });

  it("is accepted by the policy", () => {
    const nonce = createNonce();
    expect(directive(contentSecurityPolicy({ nonce, development: false }), "script-src")).toBe(
      `script-src 'self' 'nonce-${nonce}' 'strict-dynamic' https://apis.google.com https://accounts.google.com/gsi/client`,
    );
  });
});
