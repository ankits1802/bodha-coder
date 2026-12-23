import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CertificateList } from "../CertificateList";

describe("the certificates of a sign-in connection", () => {
  it("say the year they expire", () => {
    const certificate = { value: "MIIC-synthetic", sha256: "ab12", subject: "CN=idp.example.com", expires_at: "2027-12-01T12:00:00Z" };
    render(<CertificateList certificates={[certificate]} onRemove={vi.fn()} now={new Date("2026-12-23T12:00:00Z")} />);
    expect(screen.getByText("Expires 1 Dec 2027")).toBeInTheDocument();
  });
});
