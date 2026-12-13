import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FileButton } from "../FileButton";

describe("FileButton", () => {
  it("is a pill button, never the browser's bare file control, and hands over the chosen file", async () => {
    const onFiles = vi.fn();
    const { container } = render(<FileButton label="Choose metadata file" accept=".xml" onFiles={onFiles} />);
    expect(screen.getByRole("button", { name: "Choose metadata file" })).toBeInTheDocument();
    expect(screen.queryByText("No file chosen")).not.toBeInTheDocument();
    const input = container.querySelector("input[type=file]");
    if (!(input instanceof HTMLInputElement)) throw new Error("no file input");
    expect(input).toHaveAttribute("aria-hidden", "true");
    expect(input).toHaveAttribute("tabindex", "-1");
    const file = new File(["<EntityDescriptor/>"], "idp.xml", { type: "text/xml" });
    await userEvent.setup().upload(input, file);
    expect(onFiles).toHaveBeenCalledWith([file]);
    expect(input.value).toBe("");
  });
});
