import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { spaced } from "../spaced";

describe("spaced", () => {
  it("puts one space between each two children and none around them, leaving out the empty ones", () => {
    const children = [<span key="name">Elena Varga</span>, null, false, <span key="count">3 flagged</span>, "Overdue"];
    const { container } = render(<p>{spaced(children)}</p>);
    expect(container.querySelector("p")?.textContent).toBe("Elena Varga 3 flagged Overdue");
  });

  it("leaves a single child as it is", () => {
    const { container } = render(<p>{spaced(<span>Elena Varga</span>)}</p>);
    expect(container.querySelector("p")?.textContent).toBe("Elena Varga");
  });
});
