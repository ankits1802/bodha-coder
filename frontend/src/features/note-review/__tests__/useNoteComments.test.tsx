import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { getCommentPeople, getComments, postComment, removeComment } from "@/lib/api/comments";
import type { NoteComment } from "@/lib/api/types";
import { useNoteComments } from "../useNoteComments";

vi.mock("@/lib/api/comments", () => ({ getComments: vi.fn(), getCommentPeople: vi.fn(), postComment: vi.fn(), removeComment: vi.fn() }));

const FIRST: NoteComment = {
  id: "c-1",
  finding_key: "em",
  body: "Time supports the level.",
  author_name: "Ana Admin",
  author_role: "admin",
  at: "2026-11-26T15:04:00Z",
  mentions: [],
  removed: null,
  can_remove: true,
};
const SECOND: NoteComment = { ...FIRST, id: "c-2", body: "Please check the exam." };

describe("comments on a note", () => {
  it("keeps a comment posted while another was being removed", async () => {
    vi.mocked(getComments).mockResolvedValue({ items: [FIRST] } as never);
    vi.mocked(getCommentPeople).mockResolvedValue([]);
    let removed: (comment: NoteComment) => void = () => undefined;
    vi.mocked(removeComment).mockImplementation(() => new Promise((resolve) => (removed = resolve)));
    vi.mocked(postComment).mockResolvedValue(SECOND);
    const { result } = renderHook(() => useNoteComments("note-1", false));
    await waitFor(() => expect(result.current.comments).toEqual([FIRST]));

    let removing: Promise<void> = Promise.resolve();
    act(() => {
      removing = result.current.remove("c-1");
    });
    await act(() => result.current.post("em", SECOND.body, []));
    await act(async () => {
      removed({ ...FIRST, removed: { by: "Ana Admin", role: "admin", at: "2026-11-26T15:10:00Z" } });
      await removing;
    });

    expect(result.current.comments).toEqual([SECOND]);
  });
});
