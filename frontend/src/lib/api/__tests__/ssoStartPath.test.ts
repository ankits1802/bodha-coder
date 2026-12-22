import { describe, expect, it } from "vitest";
import { ssoStartPath } from "@/lib/api/sso";

const START = "/api/auth/saml/connection-1/start";

describe("ssoStartPath", () => {
  it("carries the page the person was heading to", () => {
    expect(ssoStartPath(START, "/notes/n-1")).toBe(`${START}?next=%2Fnotes%2Fn-1`);
  });

  it("starts plainly without one, or with an address that leaves the site", () => {
    expect(ssoStartPath(START, null)).toBe(START);
    expect(ssoStartPath(START, "//elsewhere.example.com")).toBe(START);
  });
});
