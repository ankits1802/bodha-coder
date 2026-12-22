# 0159 What a person typed is kept, times follow the practice, and data steps stay right under failures

Date: 2026-12-22

Amended by [0168](0168-the-access-log-keeps-which-notes-a-list-showed.md): approving one note emails the provider after the
approval is stored.

## Context

The audit of 22 December found places where the screens lost what a person had typed or showed an older
answer, and steps in the data layer that were right only while nothing failed.

## Decision

### Screens

- A comment and a provider question not yet sent are kept while the page is open. Leaving, signing out or
  switching practice asks first when prepared files would be lost.
- On the provider's page typed answers are saved on leaving and tried again after a failure. A link opened in a
  tab already in use starts afresh. The page closes when its session's time is over or the device is forgotten.
- A change made while a reload is out stays on screen, and the entry is read again.
- A date field whose text cannot be read lets go of the earlier day.
- Today moves on in a tab left open, and the queue and billing use the practice's own time zone.
- Text files are read as UTF-8 and otherwise as Windows-1252.

### Data

- Changing a visit type or payer and cancelling a question lock the note before its status is read.
- A claim file with no recorded outcome is not confirmed, rather than not delivered. A send of everything leaves
  it out. Before its visits are sent by name, Bodha looks for the file in the clearinghouse's folder; found
  there, it is recorded as delivered. When the folder cannot be listed nothing is sent. An uploaded file whose
  size differs counts as failed; a file the clearinghouse has already taken away counts as delivered.
- A visit whose claim is with the clearinghouse is not voided until the claim is rejected or did not arrive,
  which is the rule reopening already uses.
- The store's answer to a delete is read, and files it did not delete are an error. The daily sweep removes
  everything older than a day left in the folder of a purged practice.
- A purged practice's access log is archived in parts and never held whole in memory. The daily access-log purge
  commits after each practice.
- The approver and the other admins are emailed after the answer or the appointment is stored.
- Open notes of a person who can no longer review them become unassigned within five minutes, recorded as
  Bodha, and go through automatic assignment. A worker job does it, so every way of losing access is covered.

## Consequences

- A clearinghouse that does not let its folder be listed needs the file downloaded instead for an unconfirmed
  claim.
- Approving one note still emails the provider before the approval is stored.
- The database still does not enforce that linked rows share a practice.
