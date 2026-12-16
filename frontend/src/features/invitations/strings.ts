export const INVITATION_TEXT = {
  title: "Invitations",
  listLabel: "Practices that invited you",
  accept: "Accept",
  decline: "Decline",
  acceptFor: (practice: string) => `Accept the invitation from ${practice}`,
  declineFor: (practice: string) => `Decline the invitation from ${practice}`,
} as const;
