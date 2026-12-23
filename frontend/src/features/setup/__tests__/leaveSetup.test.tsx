import { fireEvent, render, screen } from "@testing-library/react";
import type { AnchorHTMLAttributes, MouseEvent } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { PracticeSetup, SetupSection } from "@/lib/api/types";
import { setupSectionPath } from "@/lib/paths";
import { SectionForm } from "../SectionForm";
import { SetupNav } from "../SetupNav";

const navigate = vi.hoisted(() => vi.fn());

interface LinkProps extends AnchorHTMLAttributes<HTMLAnchorElement> {
  href: string;
  scroll?: boolean;
  onNavigate?: (event: MouseEvent) => void;
}

vi.mock("next/link", () => ({
  default: ({ href, onNavigate, scroll, ...rest }: LinkProps) => (
    <a
      {...rest}
      href={href}
      data-scroll={scroll}
      onClick={(event) => {
        onNavigate?.(event);
        if (!event.defaultPrevented) navigate(href);
        event.preventDefault();
      }}
    />
  ),
}));
vi.mock("@/lib/api/practice", () => ({ saveSetupSection: vi.fn() }));

const SECTION: SetupSection = { complete: true, fields: ["legal_name"], optional: [], values: { legal_name: "Lakeside" } };
const SETUP = {
  sections: { practice_details: SECTION, providers: SECTION, payers: SECTION, payments: SECTION, coding_rules: SECTION },
  missing_npi: 0,
} as unknown as PracticeSetup;

function show(): void {
  render(
    <>
      <SetupNav setup={SETUP} selected="practice_details" />
      <SectionForm sectionKey="practice_details" section={SECTION} onSaved={vi.fn()} />
    </>,
  );
}

function openProviders(): void {
  fireEvent.click(screen.getByRole("link", { name: /Providers/ }));
}

beforeEach(() => {
  navigate.mockReset();
  window.history.replaceState(null, "", setupSectionPath("practice_details"));
});

describe("leaving a Setup section", () => {
  it("asks before another section throws typed changes away, and stays when told to", () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    show();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Lakeside Family Care" } });

    openProviders();
    expect(ask).toHaveBeenCalledExactlyOnceWith("Leave without saving the changes here?");
    expect(navigate).not.toHaveBeenCalled();
    expect(screen.getByRole("textbox")).toHaveValue("Lakeside Family Care");

    ask.mockReturnValue(true);
    openProviders();
    expect(navigate).toHaveBeenCalledWith(setupSectionPath("providers"));
  });

  it("opens another section without asking when nothing was changed", () => {
    const ask = vi.spyOn(window, "confirm");
    show();

    openProviders();

    expect(ask).not.toHaveBeenCalled();
    expect(navigate).toHaveBeenCalledTimes(1);
  });
});
