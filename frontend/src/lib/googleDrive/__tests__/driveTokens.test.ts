import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { DriveTokens, type MintedToken } from "../driveTokens";

const HOUR_SECONDS = 3600;
const RENEW_AT_MS = 55 * 60_000;

function minting(...tokens: string[]) {
  const mint = vi.fn<() => Promise<MintedToken>>();
  for (const token of tokens) mint.mockResolvedValueOnce({ access_token: token, expires_in: HOUR_SECONDS });
  return mint;
}

describe("short-lived Google Drive tokens", () => {
  it("keeps a token until five minutes before it expires, then mints one new token for every caller", async () => {
    let now = 0;
    const mint = minting("first", "second");
    const tokens = new DriveTokens(mint, () => now);

    expect(await Promise.all([tokens.token(), tokens.token()])).toEqual(["first", "first"]);
    now = RENEW_AT_MS - 1;
    expect(await tokens.token()).toBe("first");
    now = RENEW_AT_MS;
    expect(await Promise.all([tokens.token(), tokens.token(), tokens.token()])).toEqual(["second", "second", "second"]);
    expect(mint).toHaveBeenCalledTimes(2);
  });

  it("forgets a token Google Drive refused, but not a newer one", async () => {
    const mint = minting("first", "second");
    const tokens = new DriveTokens(mint, () => 0);

    const refused = await tokens.token();
    tokens.forget(refused);
    expect(await tokens.token()).toBe("second");
    tokens.forget(refused);
    expect(await tokens.token()).toBe("second");
    expect(mint).toHaveBeenCalledTimes(2);
  });

  it("stops minting once the server says the connection has ended", async () => {
    const ended = new ApiError(409, "drive_not_connected", "Google Drive is not connected");
    const mint = vi.fn<() => Promise<MintedToken>>().mockRejectedValue(ended);
    const tokens = new DriveTokens(mint, () => 0);

    await expect(tokens.token()).rejects.toBe(ended);
    await expect(tokens.token()).rejects.toBe(ended);
    expect(mint).toHaveBeenCalledTimes(1);
  });

  it("mints again after a passing failure", async () => {
    const mint = vi.fn<() => Promise<MintedToken>>().mockRejectedValueOnce(new ApiError(503, "unavailable", "Try again"));
    mint.mockResolvedValueOnce({ access_token: "after", expires_in: HOUR_SECONDS });
    const tokens = new DriveTokens(mint, () => 0);

    await expect(tokens.token()).rejects.toMatchObject({ status: 503 });
    expect(await tokens.token()).toBe("after");
  });
});
