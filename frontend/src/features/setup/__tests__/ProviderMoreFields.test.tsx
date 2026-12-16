import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ProviderMoreFields } from "../ProviderMoreFields";
import { draftFrom, inputFrom } from "../providerForm";

describe("ProviderMoreFields", () => {
  it("edits the last name, first name and suffix a claim carries and sends an emptied suffix as empty text", async () => {
    const draft = { ...draftFrom(null, false), last_name: "Varga", first_name: "Elena", name_suffix: "Jr" };
    const onChange = vi.fn();
    render(<ProviderMoreFields canSendTexts={false} draft={draft} errors={{}} onChange={onChange} onTouched={vi.fn()} />);

    expect(screen.getByRole("textbox", { name: "Last name, optional" })).toHaveValue("Varga");
    expect(screen.getByRole("textbox", { name: "First name, optional" })).toHaveValue("Elena");
    await userEvent.setup().clear(screen.getByRole("textbox", { name: "Suffix, optional" }));

    expect(onChange).toHaveBeenLastCalledWith("name_suffix", "");
    expect(inputFrom({ ...draft, name_suffix: "" })).toMatchObject({ last_name: "Varga", first_name: "Elena", name_suffix: "" });
  });
});
