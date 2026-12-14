import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FoldButton } from "../FoldButton";
import { LinkRow } from "../LinkRow";
import { Panel, PanelHeader } from "../Panel";
import { StatCell, StatGrid } from "../StatGrid";
import { GroupRow, Table, Td, Th, Tr } from "../Table";

describe("panel inset", () => {
  it("gives a card, a panel header, a stat cell, a link row and a folded row the same sides", () => {
    render(
      <>
        <Panel inset="card" aria-label="Signature">
          <p>Adopted 12 Dec 2026</p>
        </Panel>
        <Panel aria-label="Needs you">
          <PanelHeader title="Needs you" />
          <LinkRow href="/my-notes/n-1">
            <span>Visit 25 Nov 2026</span>
          </LinkRow>
          <FoldButton open={false} onToggle={() => undefined}>
            <span>Elena Varga</span>
          </FoldButton>
        </Panel>
        <StatGrid label="Spend">
          <StatCell label="Notes" value="12" />
        </StatGrid>
      </>,
    );
    expect(screen.getByRole("region", { name: "Signature" })).toHaveClass("px-inset");
    expect(screen.getByRole("heading", { name: "Needs you" }).parentElement).toHaveClass("px-inset");
    expect(screen.getByRole("link", { name: "Visit 25 Nov 2026" })).toHaveClass("px-inset");
    expect(screen.getByRole("button", { name: "Elena Varga" })).toHaveClass("px-inset");
    expect(screen.getByText("Notes").parentElement).toHaveClass("px-inset");
  });

  it("lines a table's outer cells and group rows up with the panel header, its inner cells 12 px apart", () => {
    render(
      <Table label="Providers">
        <thead>
          <Tr>
            <Th>Provider</Th>
            <Th>Notes</Th>
          </Tr>
        </thead>
        <tbody>
          <GroupRow colSpan={2}>Inactive</GroupRow>
          <Tr>
            <Td>Elena Varga</Td>
            <Td>12</Td>
          </Tr>
        </tbody>
      </Table>,
    );
    expect(screen.getByRole("columnheader", { name: "Provider" })).toHaveClass("px-3", "first:pl-inset", "last:pr-inset");
    expect(screen.getByRole("cell", { name: "Elena Varga" })).toHaveClass("px-3", "first:pl-inset", "last:pr-inset");
    expect(screen.getByText("Inactive")).toHaveClass("px-inset");
  });
});
