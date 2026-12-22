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

### Who reads a provider's identifiers

`GET /api/providers` gives email, phone, DEA number, licence number and licence state to admins only; other staff get
null. Only the setup pages show them. Claims are built on the server from the stored provider and are not affected.
