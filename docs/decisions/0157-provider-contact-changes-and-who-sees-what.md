# 0157 Provider contact changes and who sees what

Date: 2026-12-22

## Context

The access review of 22 December found places where access outlived the reason for it, or was used without a line in
the access log. This record states each rule added.

## Decision

### A provider's email or phone changes

When an admin changes or removes a provider's email or phone (`services/provider_contacts.py`):

- the links sent to the old address stop working, with the sessions started from them, any code not yet used is
  cleared, and the provider's remembered devices are forgotten; links sent to an address that did not change keep
  working;
- the practice's access log gets `provider contact changed`, naming each changed field with the old and new value
  masked;
- the old address gets a short notice with no patient or request details. A text goes only where texts can be sent. A
  notice that cannot be sent never undoes the change.

Open requests stay open. The next daily message brings the provider a new link at the new address. Changing only the
usual channel ends nothing, because the address is still the provider's and each request keeps its own channel.

`provider_messages` gains `retired_at` and `sent_to`, the masked address of each message (migration 0072). The sealed
signature evidence is unchanged: its fields are fixed by the seal's schema version. The access log and `sent_to` are
where a signature is matched to the address that was asked.

### Access an organization admin gave themselves

When HQ removes an organization admin, the places they gave themselves in the organization's practices end in the same
step (`services/organization_access.py`): memberships they invited themselves to, and the one they got by adding the
practice. Their sessions there end, the practice's access log and HQ activity say so, and the practice's admins are
emailed. A place another admin gave them stays. Where they are the practice's only admin the place stays too, so the
practice is never left without one, and both logs name it for HQ to follow up.

A practice that leaves its organization, or whose organization closes, keeps its members. Its access log gets
`practice left organization` with the organization admins who still have access they gave themselves, for the
practice's admins to end.

### Google Drive connections end with the membership

Being removed, leaving, or the practice closing ends the person's Drive connection there and erases the sealed token
(`drive_connections.end_drive_connections`). Once that is saved the grant is ended at Google too, as
[0154](0154-outside-connections-mail-and-trials.md) says, unless a live connection in another practice uses it.

### Lines added to the access log

`security changed` (two-step roles, sign-out time, access-log retention) is written to the practice's access log as
well as HQ activity, and opening a round's sample writes `listed notes`.

### Who reads a provider's identifiers

`GET /api/providers` gives email, phone, DEA number, licence number and licence state to admins only; other staff get
null. Only the setup pages show them. Claims are built on the server from the stored provider and are not affected.
