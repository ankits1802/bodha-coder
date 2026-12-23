# 0154 Outside connections, mail, Drive grants and trials

Date: 2026-12-22

Amends [0028](0028-subscription-billing.md), [0060](0060-ehr-connection-over-fhir.md),
[0074](0074-per-chart-billing.md), [0132](0132-lasting-drive-connection-and-folders.md) and
[0137](0137-intake-mail-kept-once-and-failures-bounded.md).

Amended 2026-12-23 by [0179](0179-what-a-session-proves-and-reaches.md): files held to split count for a trial.

## Decision

- **Outbound requests** ask for plain bodies, count the bytes received, unpack one gzip layer at most under the same
  limit, and have 120 seconds for a whole exchange (30 for SAML metadata). A practice may save its EHR connection 20
  times an hour. An EHR run is stopped 12 minutes after its start and recorded as `timeout`.
- **Mail** is opened only after its address, checks and sender are accepted. Mail to an address no practice has is
  recorded and deleted, and no copy is kept. Refused mail to a practice's address is kept as before. A mail may hold
  1,000 parts and 256 KB of headers.
- **Names** of people, practices, organizations and providers are one line without a web address (422), and only links
  to Bodha's own sites become a button in its emails.
- **Google Drive.** Removing a person, a person leaving, ending the access an organization admin gave themselves, closing
  a practice, and connecting another Google account end the grant that is no longer used, at Google too, unless another
  of the person's practices uses it. If Google cannot be reached, the stored
  token is deleted all the same.
- **Trials.** A practice on trial reads and adds at most 10,000 files in 24 hours: a 5,000-note upload, the largest a
  practice has named ([0101](0101-large-uploads.md)), can be previewed and then sent. The larger of the
  files read and the notes added is counted. Past it an upload is refused (409); folder, email and EHR intake wait. A
  paying practice has no such limit.
- **The clearinghouse** is reached from four threads of its own, so a slow server never holds up other work.
- **PayPal events** are limited to 600 in 15 minutes from one address, before anything is asked of PayPal.

## Consequences

- Trial practices used for load tests stay under the ceiling or are set to a paid plan first.
