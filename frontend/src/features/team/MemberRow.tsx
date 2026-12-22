import { MemberIdentity, MemberLastSeen, MemberTwoStep } from "@/components/shared/MemberCells";
import { MenuButton, type MenuItem } from "@/components/ui/MenuButton";
import { Select } from "@/components/ui/Select";
import { StatusDot } from "@/components/ui/StatusDot";
import { Td, Tr } from "@/components/ui/Table";
import type { StaffRole, TeamMember } from "@/lib/api/types";
import { MEMBER_STATUS_LABELS, ROLE_LABELS } from "@/lib/labels";
import { STAFF_ROLES } from "@/lib/roles";
import { TEAM_TEXT, type ConfirmKind, type SendKind } from "./strings";

export interface MemberActions {
  onRole: (member: TeamMember, role: StaffRole) => void;
  onConfirm: (kind: ConfirmKind, member: TeamMember) => void;
  onSend: (kind: SendKind, member: TeamMember) => void;
  onActivity: (member: TeamMember) => void;
}

interface MemberRowProps extends MemberActions {
  member: TeamMember;
  isSelf: boolean;
}

function menuFor(member: TeamMember, isSelf: boolean, props: Omit<MemberActions, "onRole">): MenuItem[] {
  const words = TEAM_TEXT.menu;
  const items: MenuItem[] = [{ key: "activity", label: words.activity, onSelect: () => props.onActivity(member) }];
  if (isSelf) return items;
  if (member.mfa_enabled) items.push({ key: "reset", label: words.reset, onSelect: () => props.onConfirm("reset", member) });
  if (member.status === "invited") items.push({ key: "resend", label: words.resend, onSelect: () => props.onSend("invite", member) });
  if (member.status === "active") items.push({ key: "password", label: words.passwordReset, onSelect: () => props.onSend("password", member) });
  if (member.status === "blocked") items.push({ key: "unblock", label: words.unblock, onSelect: () => props.onConfirm("unblock", member) });
  if (member.status === "active") items.push({ key: "block", label: words.block, tone: "danger", onSelect: () => props.onConfirm("block", member) });
  items.push({ key: "remove", label: words.remove, tone: "danger", onSelect: () => props.onConfirm("remove", member) });
  return items;
}

function LastActive({ member }: { member: TeamMember }) {
  if (member.status === "invited") return <StatusDot size="cell" tone="neutral">{MEMBER_STATUS_LABELS.invited}</StatusDot>;
  if (member.status === "blocked") return <StatusDot size="cell" tone="bad">{MEMBER_STATUS_LABELS.blocked}</StatusDot>;
  return <MemberLastSeen member={member} />;
}

export function MemberRow({ member, isSelf, onRole, onConfirm, onSend, onActivity }: MemberRowProps) {
  const blocked = member.status === "blocked";
  const editable = !isSelf && !blocked && member.role !== "hq";
  return (
    <Tr>
      <Td part="title">
        <MemberIdentity member={member} isSelf={isSelf} />
      </Td>
      <Td>
        {editable ? (
          <Select<StaffRole>
            variant="inline"
            label={TEAM_TEXT.roleFor(member.name)}
            value={member.role as StaffRole}
            options={STAFF_ROLES.map((role) => ({ value: role, label: ROLE_LABELS[role] }))}
            onChange={(role) => onRole(member, role)}
          />
        ) : (
          <span className="px-2 text-callout text-secondary">{ROLE_LABELS[member.role]}</span>
        )}
      </Td>
      <Td label={TEAM_TEXT.columns.twoStep}>
        <MemberTwoStep member={member} />
      </Td>
      <Td>
        <LastActive member={member} />
      </Td>
      <Td part="menu" className="w-10">
        <MenuButton label={TEAM_TEXT.moreFor(member.name)} items={menuFor(member, isSelf, { onConfirm, onSend, onActivity })} />
      </Td>
    </Tr>
  );
}
