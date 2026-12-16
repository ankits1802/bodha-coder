import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { CodeInput } from "../CodeInput";

function CodeHarness({ start }: { start: string }) {
  const [value, setValue] = useState(start);
  return <CodeInput value={value} onChange={setValue} label="Code" digitLabel={(position) => `Digit ${position}`} />;
}

function boxes(): string[] {
  return [1, 2, 3, 4, 5, 6].map((position) => (screen.getByLabelText(`Digit ${position}`) as HTMLInputElement).value);
}

describe("the six code boxes", () => {
  it("replaces only the digit typed over", async () => {
    const user = userEvent.setup();
    render(<CodeHarness start="123456" />);

    await user.click(screen.getByLabelText("Digit 3"));
    await user.keyboard("9");

    expect(boxes()).toEqual(["1", "2", "9", "4", "5", "6"]);
  });

  it("clears only the box Backspace is pressed in, then the one before it", async () => {
    const user = userEvent.setup();
    render(<CodeHarness start="123456" />);

    await user.click(screen.getByLabelText("Digit 3"));
    await user.keyboard("{Backspace}");
    expect(boxes()).toEqual(["1", "2", "", "4", "5", "6"]);

    await user.keyboard("{Backspace}");
    expect(boxes()).toEqual(["1", "", "", "4", "5", "6"]);
    expect(screen.getByLabelText("Digit 2")).toHaveFocus();
  });

  it("fills the boxes from the one pasted into", async () => {
    const user = userEvent.setup();
    render(<CodeHarness start="" />);

    await user.click(screen.getByLabelText("Digit 1"));
    await user.paste("654 321");

    expect(boxes()).toEqual(["6", "5", "4", "3", "2", "1"]);
  });
});
