import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { closeOverlay, openOverlay } from "@/components/shared/overlays";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { searchNotes } from "@/lib/api/search";
import { clearSession, setSession } from "@/lib/session/store";
import { SearchPalette } from "../SearchPalette";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/lib/api/search", () => ({ searchNotes: vi.fn() }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

describe("SearchPalette pages", () => {
  afterEach(() => {
    closeOverlay();
    clearSession();
    vi.mocked(searchNotes).mockReset();
  });

  it("offers Appearance when the words ask for it and closes on the way there", async () => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(searchNotes).mockResolvedValue({ items: [], limit: 50 });
    render(<SearchPalette />);
    act(() => openOverlay("search"));
    const box = await screen.findByRole("combobox", { name: "Search" });
    fireEvent.change(box, { target: { value: "re" } });
    expect(screen.queryByRole("navigation", { name: "Pages" })).not.toBeInTheDocument();

    fireEvent.change(box, { target: { value: "Dark mode" } });
    const link = within(screen.getByRole("navigation", { name: "Pages" })).getByRole("link", { name: /Appearance/ });

    expect(link).toHaveAttribute("href", "/account#appearance");
    expect(link).toHaveTextContent("Account");
    fireEvent.click(link);
    await waitFor(() => expect(screen.queryByRole("combobox", { name: "Search" })).not.toBeInTheDocument());
  });
});
