import { describe, expect, it } from "vitest";
import { FORGOT_PASSWORD_TEXT } from "@/features/forgot-password/strings";
import { SET_PASSWORD_TEXT } from "@/features/set-password/strings";
import { SIGN_UP_TEXT } from "@/features/sign-up/strings";
import { VERIFY_DOMAIN_TEXT } from "@/features/verify-domain/strings";

describe("browser tab titles of the public pages", () => {
  it("are in title case, as every heading is", () => {
    const titles = [FORGOT_PASSWORD_TEXT, SET_PASSWORD_TEXT, SIGN_UP_TEXT, VERIFY_DOMAIN_TEXT].map((text) => text.pageTitle);
    expect(titles).toEqual(["Reset Password", "Set Password", "Start Your Free Trial", "Confirm Email Domain"]);
  });
});
