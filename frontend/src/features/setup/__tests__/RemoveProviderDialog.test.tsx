import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { removeProvider } from "@/lib/api/practice";
import type { Provider } from "@/lib/api/types";
import { RemoveProviderDialog } from "../RemoveProviderDialog";

vi.mock("@/lib/api/practice", () => ({ removeProvider: vi.fn() }));

const VARGA = { id: "prov-1", name: "Elena Varga" } as Provider;

describe("RemoveProviderDialog", () => {
  it("says a provider with notes stays as inactive, and reports what the server did", async () => {
    vi.mocked(removeProvider).mockResolvedValue({ outcome: "deactivated" });
    const onRemoved = vi.fn();
    render(<RemoveProviderDialog provider={VARGA} onClose={() => undefined} onRemoved={onRemoved} />);
    expect(screen.getByRole("dialog", { name: "Remove Elena Varga?" })).toHaveTextContent("made inactive instead");
    await userEvent.setup().click(screen.getByRole("button", { name: "Remove" }));
    await waitFor(() => expect(onRemoved).toHaveBeenCalledWith(VARGA, "deactivated"));
    expect(removeProvider).toHaveBeenCalledWith("prov-1");
  });

  it("keeps the dialog open with the reason when the server refuses", async () => {
    vi.mocked(removeProvider).mockRejectedValue(new ApiError(404, "not_found", "provider not found"));
    const onRemoved = vi.fn();
    render(<RemoveProviderDialog provider={VARGA} onClose={() => undefined} onRemoved={onRemoved} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("Provider not found")).toBeInTheDocument();
    expect(onRemoved).not.toHaveBeenCalled();
  });
});
