# 0179 What a session proves and reaches, and what a trial reads

Date: 2026-12-23

Amends [0154](0154-outside-connections-mail-and-trials.md),
[0156](0156-sign-in-that-does-not-strand-people.md) and
[0169](0169-single-sign-on-opens-only-its-owners-practices.md).

## Context

A review of sign-in, files to split and the access log on 23 December asked that each session carries its own proof,
that a sign-in changes only what it opens, and that the limits and the log cover the newest screens too.

## Decision

- **A session records its own two-step** (`sessions.two_step_passed`, migration 0083), and `core.deps.passed_two_step`
  is the one check, for a renewal, a practice switch and the organization pages. A session from before the column has no
  value and goes on, so the release signs nobody out.
- **Setting up two-step ends every other session** of the person, on the first phone as on a new one, and emails them. An
  email that cannot be sent does not stop the set-up.
- **Leaving a practice and declining an invitation** follow the reach of the sign-in, as accepting one does.
- **Devices.** A single sign-on session lists and signs out the devices in its owner's practices and those it started
  itself. A person's own sign-in still sees and ends them all.
- **Two-step is set up from the person's own sign-in** when they also work outside the owner of the single sign-on. So
  that nobody is left without a way, their own sign-in asks for it when a practice that opens only through single sign-on
  needs it for their role.
- **Sessions end when single sign-on starts to apply**: for an admin taken off break-glass, and for the members it
  covers when their practice joins an organization that requires it. Only sessions begun with their own sign-in end, and
  the admin who saves stays signed in.
- **Trials.** Files held to split count towards the 10,000 files in 24 hours, and a person's file is held only while there
  is room. A trial has at most 120 scanned pages of one file read by the page reader (`SCAN_PAGE_CAP`); Gemini still sees
  the others as pictures. A paying practice has neither limit.
- **Access log.** Listing the files to split, and opening one once its notes are found, are recorded with the file ids.
  Changes to facilities, the CLIA number and specialty lists are in the practice's own log as well as in HQ activity.

## Considered

Checking single sign-on at every renewal. Sessions from before 0169 do not say how they began, so that would sign out
people who did use single sign-on, and the admin who had just required it.

## Consequences

- A person who sets up two-step signs in again on their other devices.
- Some people who work for two owners are asked for two-step at their own sign-in as well.
- An uploaded file that is then held to split counts twice for a trial, because it is read twice.
