import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { saveFile } from "@/lib/download";
import { RecoveryCodeList } from "../RecoveryCodeList";

vi.mock("@/lib/download", () => ({ saveFile: vi.fn() }));

describe("RecoveryCodeList", () => {
  it("saves the codes one to a line in a file named for Bodha Assure", async () => {
    render(<RecoveryCodeList codes={["ab12-cd34", "ef56-gh78"]} />);

    await userEvent.setup().click(screen.getByRole("button", { name: "Download" }));

    const [blob, fileName] = vi.mocked(saveFile).mock.calls[0] ?? [];
    expect(fileName).toBe("bodha-assure-recovery-codes.txt");
    expect(await (blob ?? new Blob()).text()).toBe("ab12-cd34\nef56-gh78\n");
  });
});
