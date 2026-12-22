import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { DatePicker } from "../DatePicker";

function SavedDay() {
  const [day, setDay] = useState<string | null>("1962-03-04");
  return (
    <>
      <DatePicker label="Birth date" value={day} onChange={setDay} onUnread={() => setDay(null)} />
      <output>{day ?? "no day"}</output>
    </>
  );
}

describe("a date field whose text cannot be read", () => {
  it("lets go of the earlier day, so the form cannot save it", () => {
    render(<SavedDay />);
    fireEvent.change(screen.getByRole("textbox", { name: "Birth date" }), { target: { value: "03/04/196" } });
    expect(screen.getByRole("status")).toHaveTextContent("no day");
  });

  it("passes on the day once it can be read again", () => {
    render(<SavedDay />);
    const field = screen.getByRole("textbox", { name: "Birth date" });
    fireEvent.change(field, { target: { value: "03/04/19" } });
    fireEvent.change(field, { target: { value: "03/04/1926" } });
    expect(screen.getByRole("status")).toHaveTextContent("1926-03-04");
  });

  it("goes back to the earlier day on Escape", () => {
    render(<SavedDay />);
    const field = screen.getByRole("textbox", { name: "Birth date" });
    fireEvent.change(field, { target: { value: "03/04/19" } });
    fireEvent.keyDown(field, { key: "Escape" });
    expect(field).toHaveValue("4 Mar 1962");
    expect(screen.getByRole("status")).toHaveTextContent("1962-03-04");
  });

  it("says so when Enter is pressed", () => {
    render(<SavedDay />);
    const field = screen.getByRole("textbox", { name: "Birth date" });
    fireEvent.change(field, { target: { value: "13/04/1926" } });
    fireEvent.keyDown(field, { key: "Enter" });
    expect(screen.getByText("Not a date")).toBeVisible();
  });
});
