# Decision log

One short record per decision, numbered in order. Records are history: a later choice is a new record,
and the earlier one is left as it was decided (some carry a short "Amended" note). The status says
whether a record still holds as written: `current`, or `amended by` the records that changed part of
it. No record has been replaced as a whole, so none is `superseded`. Records 0001 to 0024 carry no date
line; their date is the commit that added them.

| No. | Decision | Date | Status |
|---|---|---|---|
| [0001](0001-stack-and-legacy.md) | Stack and the legacy application | 2026-11-26 | current |
| [0002](0002-reuse-chartmate.md) | Reuse ChartMate's code sets and review flows | 2026-11-26 | amended by [0113](0113-bulk-audit.md) |
| [0003](0003-revisions-and-storage.md) | Every result and decision is a stored revision | 2026-11-26 | current |
| [0004](0004-routing.md) | Lanes | 2026-11-26 | amended by [0043](0043-one-findings-list-and-returns.md), [0066](0066-ask-for-addendum-and-questions-first.md) |
| [0005](0005-provider-addenda.md) | Provider questions | 2026-11-26 | amended by [0082](0082-provider-requests-that-respect-the-provider.md) |
| [0006](0006-frozen-initial-migration.md) | The first migration runs frozen SQL | 2026-11-26 | current |
| [0007](0007-frontend-toolchain.md) | Frontend toolchain versions | 2026-11-26 | current |
| [0008](0008-google-sign-in-and-recovery-codes.md) | Google sign-in, recovery codes and account security | 2026-11-26 | amended by [0026](0026-self-serve-sign-up.md), [0028](0028-subscription-billing.md) |
| [0009](0009-email-and-texts-through-aws.md) | Email through SES, texts through SNS or Twilio | 2026-11-26 | amended by [0030](0030-texts-only-when-set-up.md) |
| [0010](0010-modifiers-add-ons-and-hcc.md) | Modifiers, add-on codes, CPT-only claims, critical care and risk adjustment | 2026-11-26 | amended by [0014](0014-units-and-medicare-national-estimates.md), [0054](0054-prolonged-service-99417.md) |
| [0011](0011-practice-deletion-and-retention.md) | Replaced PDFs, access-log retention and deleting a practice | 2026-11-27 | amended by [0038](0038-seven-year-retention-and-tamper-evidence.md) |
| [0012](0012-vertex-ai.md) | Gemini on Vertex AI for PHI | 2026-11-27 | current |
| [0013](0013-postgres-job-queue-no-sqs.md) | The job queue stays in Postgres; no SQS | 2026-11-27 | amended by [0111](0111-parallel-reading.md) |
| [0014](0014-units-and-medicare-national-estimates.md) | Units on the claim and Medicare national estimates | 2026-11-27 | amended by [0054](0054-prolonged-service-99417.md), [0081](0081-medicare-2027-changes.md) |
| [0015](0015-assignment-digests-and-provider-switch.md) | Who may assign notes, when the daily summary goes out, and how a provider moves between requests | 2026-11-27 | amended by [0082](0082-provider-requests-that-respect-the-provider.md), [0084](0084-morning-email-names-what-needs-help.md), [0114](0114-note-size-assignment-and-cost-alert.md), [0148](0148-storage-errors-locks-ehr-pull-and-release-notes.md) |
| [0016](0016-containers-and-deployment.md) | Containers, logs and the AWS reference deployment | 2026-11-27 | amended by [0111](0111-parallel-reading.md) |
| [0017](0017-remittance-intake-query-governance.md) | Remittance loop, automatic intake and query governance | 2026-11-27 | amended by [0038](0038-seven-year-retention-and-tamper-evidence.md), [0046](0046-email-intake.md), [0082](0082-provider-requests-that-respect-the-provider.md), [0084](0084-morning-email-names-what-needs-help.md) |
| [0018](0018-defensibility-features.md) | Defensibility: audit defense packet, same-provider day checks and the E/M level mix | 2026-11-27 | amended by [0036](0036-review-audit-trail.md), [0080](0080-coding-rule-fixes.md), [0083](0083-copied-text-across-notes.md) |
| [0019](0019-ncci-edits-and-payer-rules.md) | NCCI edits, payer rules and claim lines | 2026-11-27 | amended by [0036](0036-review-audit-trail.md), [0052](0052-ncci-bypass-by-relationship.md), [0080](0080-coding-rule-fixes.md), [0081](0081-medicare-2027-changes.md), [0093](0093-provider-answers-round-agreement-and-remind-all.md), [0141](0141-code-sets-and-claim-lines.md) |
| [0020](0020-measured-accuracy-and-earned-autonomy.md) | Measured accuracy and earned autonomy | 2026-11-27 | amended by [0049](0049-synthetic-gold-set.md), [0053](0053-blind-audits-read-the-claim-as-uploaded.md), [0055](0055-evaluations-score-claim-lines.md) |
| [0021](0021-mips-codes-verified.md) | MIPS reporting codes verified against the CMS 2026 specifications | 2026-11-27 | current |
| [0022](0022-typed-responses.md) | Typed API responses and generated frontend types | 2026-11-27 | current |
| [0023](0023-demo-model-backend.md) | Demo model backend | 2026-11-27 | current |
| [0024](0024-ergonomics-pass.md) | Fewer steps and less waiting for the people who work notes all day | 2026-11-27 | amended by [0041](0041-streamlined-navigation-and-first-day.md) |
| [0025](0025-staging-on-aws.md) | Staging on AWS with OpenTofu | 2026-11-27 | amended by [0048](0048-vercel-retired.md), [0146](0146-releases-gated-on-ci-and-checked-after-rollout.md) |
| [0026](0026-self-serve-sign-up.md) | Self-serve sign-up and more sign-in services | 2026-11-27 | amended by [0033](0033-hq-on-its-own-host.md), [0037](0037-multi-practice-membership.md), [0044](0044-organizations-and-domain-join.md), [0048](0048-vercel-retired.md) |
| [0027](0027-own-select-and-date-picker.md) | Our own select and date picker | 2026-11-27 | current |
| [0028](0028-subscription-billing.md) | Subscription billing with Stripe and PayPal | 2026-11-27 | amended by [0037](0037-multi-practice-membership.md), [0041](0041-streamlined-navigation-and-first-day.md), [0044](0044-organizations-and-domain-join.md), [0057](0057-organization-admins-keep-billing-access.md), [0074](0074-per-chart-billing.md) |
| [0029](0029-nonce-content-security-policy.md) | A nonce for every page's scripts | 2026-11-27 | amended by [0090](0090-original-pdf-in-note-review.md) |
| [0030](0030-texts-only-when-set-up.md) | Texts only when they can be sent | 2026-11-27 | current |
| [0031](0031-pricing-rendered-on-the-server.md) | Pricing rendered on the server | 2026-11-27 | current |
| [0032](0032-product-name.md) | Product name: Bodha Assure | 2026-11-28 | current |
| [0033](0033-hq-on-its-own-host.md) | HQ on its own host, with its own accounts | 2026-11-28 | amended by [0063](0063-longer-sign-in.md) |
| [0034](0034-sample-review-and-pricing-teaser.md) | Sample review and pricing teaser on the landing page | 2026-11-28 | current |
| [0035](0035-model-spend-per-provider.md) | Model spend per practice and per provider | 2026-11-28 | amended by [0042](0042-inbox-upload-matching-queue-views-hq-page.md), [0114](0114-note-size-assignment-and-cost-alert.md) |
| [0036](0036-review-audit-trail.md) | Review audit trail | 2026-11-28 | amended by [0038](0038-seven-year-retention-and-tamper-evidence.md) |
| [0037](0037-multi-practice-membership.md) | One person, several practices | 2026-11-28 | amended by [0038](0038-seven-year-retention-and-tamper-evidence.md), [0089](0089-provider-accounts.md) |
| [0038](0038-seven-year-retention-and-tamper-evidence.md) | Seven-year retention and tamper evidence | 2026-11-28 | amended by [0046](0046-email-intake.md), [0107](0107-batch-void-sample-presets-and-window-rows.md) |
| [0039](0039-first-sign-in-tour.md) | A tour on first sign-in | 2026-11-28 | amended by [0041](0041-streamlined-navigation-and-first-day.md) |
| [0040](0040-e-signatures-and-sealed-records.md) | Electronic signatures and sealed records | 2026-11-28 | current |
| [0041](0041-streamlined-navigation-and-first-day.md) | Fewer sidebar entries and a guided first day | 2026-11-28 | amended by [0064](0064-everyone-uploads.md), [0113](0113-bulk-audit.md) |
| [0042](0042-inbox-upload-matching-queue-views-hq-page.md) | Inbox, upload matching, queue views and the HQ practice page | 2026-11-28 | amended by [0043](0043-one-findings-list-and-returns.md) |
| [0043](0043-one-findings-list-and-returns.md) | One findings list, and returns to the coder that keep their reason | 2026-11-28 | amended by [0066](0066-ask-for-addendum-and-questions-first.md), [0102](0102-engineering-leftovers-of-6-december.md), [0104](0104-note-review-in-four-tabs.md) |
| [0044](0044-organizations-and-domain-join.md) | Organizations, combined billing and joining by email domain | 2026-11-28 | amended by [0057](0057-organization-admins-keep-billing-access.md), [0074](0074-per-chart-billing.md), [0086](0086-organization-only-sign-in.md), [0089](0089-provider-accounts.md) |
| [0045](0045-practice-measures-and-usage-timing.md) | Practice-defined quality measures and privacy-safe usage timing | 2026-11-28 | current |
| [0046](0046-email-intake.md) | Email intake: an address per practice, checked by the worker | 2026-11-28 | amended by [0137](0137-intake-mail-kept-once-and-failures-bounded.md) |
| [0047](0047-error-tracking-off-until-configured.md) | Error tracking with Sentry, off until configured | 2026-11-28 | current |
| [0048](0048-vercel-retired.md) | Vercel retired | 2026-11-28 | current |
| [0049](0049-synthetic-gold-set.md) | A synthetic gold set for measured accuracy | 2026-11-28 | amended by [0052](0052-ncci-bypass-by-relationship.md), [0054](0054-prolonged-service-99417.md), [0055](0055-evaluations-score-claim-lines.md), [0059](0059-payer-known-when-the-note-is-read.md), [0067](0067-billed-level-rails-and-cdi-against-billed-codes.md), [0080](0080-coding-rule-fixes.md) |
| [0050](0050-browser-journeys-and-production-canary.md) | Browser journeys in CI and a nightly production canary | 2026-11-28 | amended by [0146](0146-releases-gated-on-ci-and-checked-after-rollout.md) |
| [0051](0051-clearinghouse-837p.md) | Claims to a clearinghouse as X12 837P, beside the claim lines CSV | 2026-11-28 | current |
| [0052](0052-ncci-bypass-by-relationship.md) | NCCI pair edits are bypassed by the modifier that fits the pair | 2026-11-28 | current |
| [0053](0053-blind-audits-read-the-claim-as-uploaded.md) | Blind audits freeze Bodha's suggestion from the claim as uploaded | 2026-11-28 | current |
| [0054](0054-prolonged-service-99417.md) | CPT 99417 for prolonged office time, beside Medicare's G2212 | 2026-11-28 | amended by [0059](0059-payer-known-when-the-note-is-read.md), [0080](0080-coding-rule-fixes.md), [0141](0141-code-sets-and-claim-lines.md) |
| [0055](0055-evaluations-score-claim-lines.md) | Evaluation runs score procedure lines, add-ons, units and place of service | 2026-11-28 | current |
| [0056](0056-hq-plan-on-renewal-and-status-follows-plan.md) | HQ sets the plan with the renewal, and a practice's status follows its plan | 2026-11-28 | current |
| [0057](0057-organization-admins-keep-billing-access.md) | Organization admins keep billing access after their organization's plan ends | 2026-11-28 | amended by [0086](0086-organization-only-sign-in.md) |
| [0058](0058-figures-open-their-records.md) | A dashboard figure opens the records it counts | 2026-11-28 | current |
| [0059](0059-payer-known-when-the-note-is-read.md) | The payer is known when the note is read | 2026-11-28 | amended by [0080](0080-coding-rule-fixes.md) |
| [0060](0060-ehr-connection-over-fhir.md) | EHR connection: signed visit notes pulled over FHIR | 2026-11-28 | amended by [0110](0110-visit-level-fixes-of-12-december.md), [0114](0114-note-size-assignment-and-cost-alert.md) |
| [0061](0061-saml-single-sign-on.md) | SAML 2.0 single sign-on for practices and organizations | 2026-11-28 | current |
| [0062](0062-accessibility-sweep-of-every-screen.md) | A WCAG 2.2 AA sweep of every screen in CI | 2026-11-28 | current |
| [0063](0063-longer-sign-in.md) | People stay signed in for days, not minutes | 2026-11-28 | current |
| [0064](0064-everyone-uploads.md) | Everyone in a practice can upload, and the drop area is always in view | 2026-11-28 | amended by [0089](0089-provider-accounts.md) |
| [0065](0065-appearance.md) | Appearance: theme, text size and reduce motion for each person | 2026-11-28 | amended by [0087](0087-wider-screens-and-quicker-setup.md), [0103](0103-small-items-of-6-december.md) |
| [0066](0066-ask-for-addendum-and-questions-first.md) | Ask for addendum replaces Return to coder, and questions come first in the review | 2026-11-30 | amended by [0070](0070-written-questions-and-the-summary.md), [0102](0102-engineering-leftovers-of-6-december.md), [0104](0104-note-review-in-four-tabs.md), [0112](0112-note-review-after-12-december.md) |
| [0067](0067-billed-level-rails-and-cdi-against-billed-codes.md) | The billed visit level is checked, not repeated, and the CDI review reads the billed codes | 2026-11-30 | amended by [0078](0078-evidence-locked-visit-levels.md), [0103](0103-small-items-of-6-december.md) |
| [0068](0068-word-notes.md) | Word (.docx) notes are set into a PDF where they arrive | 2026-11-30 | amended by [0102](0102-engineering-leftovers-of-6-december.md) |
| [0069](0069-providers-by-month.md) | Providers by month on Insights | 2026-11-30 | amended by [0073](0073-flagged-providers-on-compliance.md), [0083](0083-copied-text-across-notes.md), [0093](0093-provider-answers-round-agreement-and-remind-all.md), [0103](0103-small-items-of-6-december.md) |
| [0070](0070-written-questions-and-the-summary.md) | Questions the coder writes, and a summary that names the billed and supported codes | 2026-11-30 | amended by [0112](0112-note-review-after-12-december.md) |
| [0071](0071-service-tiers.md) | Service tiers per practice, set by Bodha HQ and priced per chart | 2026-11-30 | amended by [0074](0074-per-chart-billing.md), [0077](0077-hq-switches-practice-checks.md), [0087](0087-wider-screens-and-quicker-setup.md), [0095](0095-two-plans.md) |
| [0072](0072-refined-assessment-and-plan-for-the-coder.md) | A refined assessment and plan for the coder, never for the provider | 2026-11-30 | current |
| [0073](0073-flagged-providers-on-compliance.md) | Flagged providers on the Compliance page | 2026-11-30 | amended by [0079](0079-visit-level-card-and-why.md), [0103](0103-small-items-of-6-december.md) |
| [0074](0074-per-chart-billing.md) | Practices pay per chart read, at the rate of their tier, through Stripe | 2026-11-30 | amended by [0076](0076-paypal-charged-monthly-from-a-saved-account.md), [0095](0095-two-plans.md), [0102](0102-engineering-leftovers-of-6-december.md) |
| [0075](0075-practice-rules-reach-the-engine.md) | The practice's coding rules reach the engine, and reviewer commentary in a note is ignored | 2026-11-30 | current |
| [0076](0076-paypal-charged-monthly-from-a-saved-account.md) | PayPal stays: a saved PayPal account charged once a month for the charts read | 2026-11-30 | current |
| [0077](0077-hq-switches-practice-checks.md) | Bodha HQ switches each practice's checks | 2026-11-30 | current |
| [0078](0078-evidence-locked-visit-levels.md) | Visit levels locked to verified, itemised evidence | 2026-12-04 | amended by [0088](0088-colour-groups-sampling-and-provider-level-steps.md), [0110](0110-visit-level-fixes-of-12-december.md), [0117](0117-engine-fixes-after-review.md), [0124](0124-reading-reliability.md), [0141](0141-code-sets-and-claim-lines.md) |
| [0079](0079-visit-level-card-and-why.md) | A visit-level card, gap questions, and a Why for every suggested code | 2026-12-04 | amended by [0087](0087-wider-screens-and-quicker-setup.md), [0088](0088-colour-groups-sampling-and-provider-level-steps.md), [0104](0104-note-review-in-four-tabs.md) |
| [0080](0080-coding-rule-fixes.md) | Coding rule fixes: telehealth families, prolonged time, stays, same-day visits, places and conventions | 2026-12-04 | amended by [0109](0109-same-visit-duplicates.md), [0141](0141-code-sets-and-claim-lines.md) |
| [0081](0081-medicare-2027-changes.md) | Medicare changes from 2027-01-01 | 2026-12-04 | amended by [0113](0113-bulk-audit.md) |
| [0082](0082-provider-requests-that-respect-the-provider.md) | Provider requests that respect the provider: stable links, one email a day, one sitting, remembered devices | 2026-12-04 | amended by [0088](0088-colour-groups-sampling-and-provider-level-steps.md), [0089](0089-provider-accounts.md), [0093](0093-provider-answers-round-agreement-and-remind-all.md), [0094](0094-owner-calls-of-6-december.md), [0106](0106-whats-missing-for-the-provider.md), [0113](0113-bulk-audit.md) |
| [0083](0083-copied-text-across-notes.md) | Copied text across notes: passage fingerprints, patterns on Compliance and the same-day clone check | 2026-12-04 | amended by [0086](0086-organization-only-sign-in.md), [0099](0099-copied-text-window-follows-repeat-visits.md) |
| [0084](0084-morning-email-names-what-needs-help.md) | The morning email names what needs an admin's help | 2026-12-04 | amended by [0086](0086-organization-only-sign-in.md), [0088](0088-colour-groups-sampling-and-provider-level-steps.md), [0098](0098-today-checks-and-least-certain-samples.md), [0100](0100-notes-from-outside-ai-tools.md) |
| [0085](0085-release-notes-to-hq.md) | Release notes reach the HQ team once per release | 2026-12-05 | amended by [0148](0148-storage-errors-locks-ehr-pull-and-release-notes.md) |
| [0086](0086-organization-only-sign-in.md) | Organization admins sign in without a practice, and HQ can invite one by email | 2026-12-05 | current |
| [0087](0087-wider-screens-and-quicker-setup.md) | Wider screens, quicker setup and upload, and highlights that lead to their finding | 2026-12-05 | amended by [0092](0092-upload-guesses.md), [0094](0094-owner-calls-of-6-december.md), [0095](0095-two-plans.md), [0104](0104-note-review-in-four-tabs.md), [0110](0110-visit-level-fixes-of-12-december.md) |
| [0088](0088-colour-groups-sampling-and-provider-level-steps.md) | Colour groups, sampled approval, and the provider's two choices on a visit level | 2026-12-05 | amended by [0093](0093-provider-answers-round-agreement-and-remind-all.md), [0094](0094-owner-calls-of-6-december.md), [0098](0098-today-checks-and-least-certain-samples.md), [0102](0102-engineering-leftovers-of-6-december.md), [0103](0103-small-items-of-6-december.md), [0106](0106-whats-missing-for-the-provider.md), [0107](0107-batch-void-sample-presets-and-window-rows.md), [0116](0116-project-notes-through-review.md) |
| [0089](0089-provider-accounts.md) | Providers sign in to Bodha Assure | 2026-12-06 | amended by [0094](0094-owner-calls-of-6-december.md), [0097](0097-original-pdf-on-the-provider-note-page.md), [0103](0103-small-items-of-6-december.md), [0106](0106-whats-missing-for-the-provider.md) |
| [0090](0090-original-pdf-in-note-review.md) | The original PDF in note review, with the highlights drawn over it | 2026-12-05 | amended by [0096](0096-highlights-on-scanned-pdfs.md), [0097](0097-original-pdf-on-the-provider-note-page.md), [0102](0102-engineering-leftovers-of-6-december.md), [0104](0104-note-review-in-four-tabs.md), [0105](0105-quotes-placed-in-part-on-the-pdf.md) |
| [0091](0091-repeat-visit-windows.md) | Repeat visits checked against windows the practice sets | 2026-12-05 | amended by [0094](0094-owner-calls-of-6-december.md), [0099](0099-copied-text-window-follows-repeat-visits.md), [0100](0100-notes-from-outside-ai-tools.md), [0107](0107-batch-void-sample-presets-and-window-rows.md) |
| [0092](0092-upload-guesses.md) | Upload guesses are kept per field and must be confirmed | 2026-12-06 | amended by [0109](0109-same-visit-duplicates.md), [0110](0110-visit-level-fixes-of-12-december.md) |
| [0093](0093-provider-answers-round-agreement-and-remind-all.md) | Provider answers in the records and Insights, round agreement on Quality, and Remind all | 2026-12-06 | amended by [0098](0098-today-checks-and-least-certain-samples.md) |
| [0094](0094-owner-calls-of-6-december.md) | The open product calls of 6 December, and evidence on the right | 2026-12-06 | amended by [0095](0095-two-plans.md), [0104](0104-note-review-in-four-tabs.md), [0145](0145-upload-audit-hq-and-setup-fixes.md) |
| [0095](0095-two-plans.md) | Two plans: Complete at 50 cents per chart, and Enterprise at a rate arranged with Bodha | 2026-12-06 | amended by [0143](0143-migration-lock-and-foreign-key-indexes.md) |
| [0096](0096-highlights-on-scanned-pdfs.md) | Highlights on scanned PDFs, from the words Textract reads | 2026-12-06 | amended by [0097](0097-original-pdf-on-the-provider-note-page.md), [0114](0114-note-size-assignment-and-cost-alert.md) |
| [0097](0097-original-pdf-on-the-provider-note-page.md) | The original PDF on the provider's note page | 2026-12-06 | current |
| [0098](0098-today-checks-and-least-certain-samples.md) | Today's checks, the same figures in the morning email, and samples where Bodha is least sure | 2026-12-06 | current |
| [0099](0099-copied-text-window-follows-repeat-visits.md) | The copied-text window follows the longest repeat-visit window | 2026-12-06 | current |
| [0100](0100-notes-from-outside-ai-tools.md) | Signs a note was drafted in an outside AI tool | 2026-12-06 | amended by [0135](0135-gemini-reads-upload-fields.md) |
| [0101](0101-large-uploads.md) | Uploads of thousands of notes go in small requests, and the queue shares the worker between practices | 2026-12-06 | amended by [0107](0107-batch-void-sample-presets-and-window-rows.md), [0109](0109-same-visit-duplicates.md), [0111](0111-parallel-reading.md), [0113](0113-bulk-audit.md), [0114](0114-note-size-assignment-and-cost-alert.md), [0116](0116-project-notes-through-review.md), [0122](0122-review-queue-batches.md), [0135](0135-gemini-reads-upload-fields.md) |
| [0102](0102-engineering-leftovers-of-6-december.md) | Engineering leftovers of 6 December: simultaneous invites, one level answer, Return to coder and the original Word file | 2026-12-06 | current |
| [0103](0103-small-items-of-6-december.md) | Small items of 6 December: the billed-level rail on screen, Bodha-sent follow-ups, sign-in emails, Appearance, older months | 2026-12-06 | current |
| [0104](0104-note-review-in-four-tabs.md) | Note review in four tabs, side by side, with every detail folded in place | 2026-12-09 | amended by [0108](0108-meat-by-element.md), [0109](0109-same-visit-duplicates.md), [0110](0110-visit-level-fixes-of-12-december.md), [0112](0112-note-review-after-12-december.md), [0120](0120-note-review-14-dec.md) |
| [0105](0105-quotes-placed-in-part-on-the-pdf.md) | Quotes placed in part on the PDF | 2026-12-09 | current |
| [0106](0106-whats-missing-for-the-provider.md) | What's missing on the provider's page and email, and 99310 supported as 99309 is accept only | 2026-12-09 | amended by [0104](0104-note-review-in-four-tabs.md), [0112](0112-note-review-after-12-december.md), [0118](0118-review-and-provider-fixes.md) |
| [0107](0107-batch-void-sample-presets-and-window-rows.md) | Void a whole batch, sample presets, and repeat-visit windows on one line | 2026-12-09 | amended by [0122](0122-review-queue-batches.md) |
| [0108](0108-meat-by-element.md) | MEAT by element: Monitor, Evaluate, Assess and Treat, each locked to a quote | 2026-12-09 | amended by [0112](0112-note-review-after-12-december.md), [0141](0141-code-sets-and-claim-lines.md) |
| [0109](0109-same-visit-duplicates.md) | The same visit twice is caught at upload and held after reading, and a file stored twice at once is already uploaded | 2026-12-09 | amended by [0113](0113-bulk-audit.md) |
| [0110](0110-visit-level-fixes-of-12-december.md) | Visit-level fixes of 12 December: drug names, problems the assessment evaluates, audit text that follows Bodha, visit type from the billed code, and the coders' tables | 2026-12-13 | amended by [0112](0112-note-review-after-12-december.md), [0117](0117-engine-fixes-after-review.md), [0121](0121-billed-code-from-the-note-and-documentation-measures.md) |
| [0111](0111-parallel-reading.md) | Reading many notes at once: no connection held while the model reads, a reader process, and pools sized to what each process can hold | 2026-12-13 | amended by [0117](0117-engine-fixes-after-review.md), [0133](0133-ten-thousand-notes-and-idle-cost.md), [0148](0148-storage-errors-locks-ehr-pull-and-release-notes.md) |
| [0112](0112-note-review-after-12-december.md) | Note review after 12 December: why the level holds, CDI as the home of the details, To fix, and Approve first | 2026-12-13 | amended by [0118](0118-review-and-provider-fixes.md), [0120](0120-note-review-14-dec.md) |
| [0113](0113-bulk-audit.md) | Bulk audit: a provider's past charts read and reported, never sent back to the provider or billed | 2026-12-13 | amended by [0114](0114-note-size-assignment-and-cost-alert.md), [0116](0116-project-notes-through-review.md), [0117](0117-engine-fixes-after-review.md), [0123](0123-google-drive-and-project-rules.md), [0124](0124-reading-reliability.md), [0141](0141-code-sets-and-claim-lines.md), [0145](0145-upload-audit-hq-and-setup-fixes.md) |
| [0114](0114-note-size-assignment-and-cost-alert.md) | Note size limits said where they bite, new notes assigned to coders automatically, and costly notes for HQ | 2026-12-13 | amended by [0116](0116-project-notes-through-review.md) |
| [0115](0115-one-build-for-each-repeated-piece.md) | One build for each repeated piece of a screen | 2026-12-13 | amended by [0118](0118-review-and-provider-fixes.md) |
| [0116](0116-project-notes-through-review.md) | Bulk audit notes go through the regular review and end in an audit verdict, never a claim | 2026-12-13 | current |
| [0117](0117-engine-fixes-after-review.md) | Engine fixes after review: no level raised without evidence, the coders' rows behind one setting, and paid model output kept | 2026-12-13 | current |
| [0118](0118-review-and-provider-fixes.md) | Review and provider fixes: Doesn't apply, Leave out kept on the server, Read again after a prompt change, and the second design pass | 2026-12-13 | amended by [0119](0119-screenshot-review-fixes.md), [0120](0120-note-review-14-dec.md) |
| [0119](0119-screenshot-review-fixes.md) | Screenshot review fixes: plan standing from the server, edges that scroll, one panel inset and plain words in the logs | 2026-12-14 | current |
| [0120](0120-note-review-14-dec.md) | Note review after the 14 December call: Audit readiness on the Overview, To fix in the provider's order, and purple section headers | 2026-12-14 | current |
| [0121](0121-billed-code-from-the-note-and-documentation-measures.md) | The billed visit code from the note's text, an explicit visit type that keeps its family, and ROS and exam measures | 2026-12-14 | amended by [0134](0134-rules-answered-by-the-model.md) and [0135](0135-gemini-reads-upload-fields.md) |
| [0122](0122-review-queue-batches.md) | The review queue in batches: one upload run is one named batch | 2026-12-14 | amended by [0129](0129-visit-month-and-week-folders.md) |
| [0123](0123-google-drive-and-project-rules.md) | Google Drive in the browser, and project rules for a bulk audit | 2026-12-14 | amended by [0130](0130-practice-rules.md) and [0131](0131-system-wise-checks-and-note-rules.md); Google Drive's token and folders superseded by [0132](0132-lasting-drive-connection-and-folders.md) |
| [0124](0124-reading-reliability.md) | Reading reliability: longer Gemini calls tried once more on a timeout, an answer format Gemini accepts, and quicker bulk audit pages | 2026-12-14 | current |
| [0125](0125-note-codes-at-upload-and-month-first-dates.md) | Visit codes a note states, from the upload table on, typed dates read month first, and exam findings written without a label | 2026-12-15 | amended by [0134](0134-rules-answered-by-the-model.md) and [0135](0135-gemini-reads-upload-fields.md) |
| [0126](0126-compact-note-header.md) | The note header folds to one line while the note or the findings scroll | 2026-12-16 | current |
| [0127](0127-every-page-and-scans-before-upload.md) | Every page, and scanned pages, are read before upload | 2026-12-16 | amended by [0135](0135-gemini-reads-upload-fields.md) |
| [0128](0128-pictures-and-scanned-pages-in-the-read.md) | Pictures and scanned pages in the read | 2026-12-16 | current |
| [0129](0129-visit-month-and-week-folders.md) | Visit month and visit week folders in the queue and in a bulk audit project | 2026-12-16 | current |
| [0130](0130-practice-rules.md) | Practice rules, copied into each bulk audit and unchecked per audit | 2026-12-16 | current |
| [0131](0131-system-wise-checks-and-note-rules.md) | Project rules as questions Gemini answers, and a note's rules on its Overview | 2026-12-16 | amended by [0134](0134-rules-answered-by-the-model.md), [0143](0143-migration-lock-and-foreign-key-indexes.md) |
| [0132](0132-lasting-drive-connection-and-folders.md) | A lasting Google Drive connection held on the server, and folders | 2026-12-16 | current |
| [0133](0133-ten-thousand-notes-and-idle-cost.md) | 10,000 notes smoke-tested in CI, a copied-text count that no longer grows with the project, and reading on Spot with a reader that follows the queue | 2026-12-16 | amended by [0136](0136-a-stop-hands-back-every-read-and-check.md) |
| [0134](0134-rules-answered-by-the-model.md) | Rules answered by the model, notes already read checked on request, and the review of systems and exam judged by the model | 2026-12-16 | current |
| [0135](0135-gemini-reads-upload-fields.md) | Gemini reads each uploaded file's provider, date, place, patient, payor and billed code, and judges the outside-AI flag | 2026-12-16 | amended by [0141](0141-code-sets-and-claim-lines.md) |
| [0136](0136-a-stop-hands-back-every-read-and-check.md) | A stopped worker or reader hands back every read and rule check in flight, with its spend | 2026-12-17 | current |
| [0137](0137-intake-mail-kept-once-and-failures-bounded.md) | Email intake keeps each message once and stops trying a message that keeps failing | 2026-12-17 | current |
| [0141](0141-code-sets-and-claim-lines.md) | CMS code sets and rules by date of service, and the lines a claim keeps | 2026-12-17 | current |
| [0143](0143-migration-lock-and-foreign-key-indexes.md) | One migration run at a time, a transaction for each migration, an index for every foreign key, and 0056 questions within 300 characters | 2026-12-17 | current |
| [0145](0145-upload-audit-hq-and-setup-fixes.md) | Upload, bulk audit, HQ and setup fixes from the audit of 17 December | 2026-12-17 | current |
| [0146](0146-releases-gated-on-ci-and-checked-after-rollout.md) | A release needs every CI job passed on its commit, fails when ECS rolls a service back, and carries the whole task definition | 2026-12-17 | current |
| [0147](0147-infrastructure-fixes-of-17-december.md) | Deploy role pinned to main, PHI isolation in the shared account, HSTS, HTTPS to the load balancer, a verified database certificate, a recorded break-glass session, and staged switches for each | 2026-12-17 | current |
| [0148](0148-storage-errors-locks-ehr-pull-and-release-notes.md) | Release notes and daily summaries reach each person once, storage errors are retried and no lock waits on storage, the EHR pull and the intake listing stay bounded, a purge deletes the emails it kept, and note links are not cached | 2026-12-17 | current |

A new record takes the next number, a `# NNNN Title` heading and a `Date:` line, and gets its row here.
When it changes an earlier record, say which one in the new record and update the earlier one's status
above.
