import { request, requestNothing } from "./client";
import type { Invitation, InvitationList, LoginResult } from "./types";

export const INVITATIONS_KEY = "invitations";

function invitationPath(practiceId: string, step: "accept" | "decline"): string {
  return `/api/auth/invitations/${encodeURIComponent(practiceId)}/${step}`;
}

export async function getInvitations(): Promise<Invitation[]> {
  const found = await request<InvitationList>("/api/auth/invitations");
  return found.invitations;
}

export function acceptInvitation(practiceId: string): Promise<LoginResult> {
  return request<LoginResult>(invitationPath(practiceId, "accept"), { method: "POST" });
}

export function declineInvitation(practiceId: string): Promise<void> {
  return requestNothing(invitationPath(practiceId, "decline"), { method: "POST" });
}
