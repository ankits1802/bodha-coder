import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { optionId } from "@/hooks/useActiveOption";
import { SearchCombobox } from "../SearchCombobox";

const PAGES = ["Today", "Review queue", "Billing"];

function Box({ onChoose }: { onChoose: (page: string) => void }) {
  const [text, setText] = useState("");
  const options = text ? PAGES : [];
  return (
    <SearchCombobox label="Search" placeholder="Search" value={text} options={options} onChange={setText} onChoose={onChoose}>
      {(list) => (
        <ul id={list.id} role="listbox" aria-label="Pages">
          {options.map((page, index) => (
            <li key={page} id={optionId(list.id, index)} role="option" aria-selected={index === list.active}>
              {page}
            </li>
          ))}
        </ul>
      )}
    </SearchCombobox>
  );
}

describe("the search box both palettes share", () => {
  it("points at the active option, moves with the arrow keys, starts again at the first when typing and chooses with Enter", async () => {
    const onChoose = vi.fn();
    const user = userEvent.setup();
    render(<Box onChoose={onChoose} />);
    const box = screen.getByRole("combobox", { name: "Search" });
    expect(box).toHaveFocus();
    expect(box).toHaveAttribute("maxLength", "100");
    expect(box).toHaveAttribute("aria-expanded", "false");

    await user.type(box, "r");
    expect(box).toHaveAttribute("aria-expanded", "true");
    expect(box).toHaveAttribute("aria-controls", screen.getByRole("listbox", { name: "Pages" }).id);
    expect(box).toHaveAttribute("aria-activedescendant", screen.getByRole("option", { name: "Today" }).id);

    await user.keyboard("{ArrowDown}");
    expect(box).toHaveAttribute("aria-activedescendant", screen.getByRole("option", { name: "Review queue" }).id);

    await user.type(box, "e");
    expect(box).toHaveAttribute("aria-activedescendant", screen.getByRole("option", { name: "Today" }).id);

    await user.keyboard("{ArrowUp}{Enter}");
    expect(onChoose).toHaveBeenCalledWith("Billing");
  });
});
