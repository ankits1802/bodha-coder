import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DateHarness, TODAY } from "./harness";

describe("DatePicker field", () => {
  it("shows the day the way the rest of the app writes it", () => {
    render(<DateHarness />);
    expect(screen.getByRole("textbox", { name: "Day" })).toHaveValue("27 Nov 2026");
  });

  it("accepts a typed day and writes it back in the app's format", () => {
    const onChange = vi.fn();
    render(<DateHarness onChange={onChange} />);
    const field = screen.getByRole("textbox", { name: "Day" });
    fireEvent.change(field, { target: { value: "2/3/2026" } });
    expect(onChange).toHaveBeenLastCalledWith("2026-02-03");
    fireEvent.blur(field);
    expect(field).toHaveValue("3 Feb 2026");
    expect(field).not.toHaveAttribute("aria-invalid");
  });

  it("marks a typed day that does not exist or is out of range, without passing it on", () => {
    const onChange = vi.fn();
    render(<DateHarness max={TODAY} onChange={onChange} />);
    const field = screen.getByRole("textbox", { name: "Day" });
    fireEvent.change(field, { target: { value: "31 Feb 2026" } });
    fireEvent.blur(field);
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveValue("31 Feb 2026");
    fireEvent.change(field, { target: { value: "28 Nov 2026" } });
    fireEvent.blur(field);
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(onChange).not.toHaveBeenCalled();
  });

  it("says under the field, in words read with it, why a typed day cannot be used", () => {
    render(<DateHarness min="2026-01-01" max={TODAY} />);
    const field = screen.getByRole("textbox", { name: "Day" });
    fireEvent.change(field, { target: { value: "31 Feb 2026" } });
    fireEvent.blur(field);
    expect(screen.getByText("Not a date")).toBeVisible();
    expect(field).toHaveAccessibleDescription("Not a date");
    fireEvent.change(field, { target: { value: "28 Nov 2026" } });
    expect(screen.queryByText("Not a date")).not.toBeInTheDocument();
    fireEvent.blur(field);
    expect(field).toHaveAccessibleDescription("Choose a day from 1 Jan 2026 to 27 Nov 2026");
  });

  it("names only the end that bounds the field", () => {
    render(<DateHarness max={TODAY} />);
    const field = screen.getByRole("textbox", { name: "Day" });
    fireEvent.change(field, { target: { value: "28 Nov 2026" } });
    fireEvent.blur(field);
    expect(screen.getByText("Choose a day on or before 27 Nov 2026")).toBeVisible();
  });

  it("passes on null when the field is cleared", () => {
    const onChange = vi.fn();
    render(<DateHarness onChange={onChange} />);
    fireEvent.change(screen.getByRole("textbox", { name: "Day" }), { target: { value: "" } });
    expect(onChange).toHaveBeenCalledWith(null);
  });
});
