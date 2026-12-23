# Bodha Assure user guide

Bodha Assure checks each visit note against the codes billed for it before the claim goes out. Your
practice adds visit notes as PDF or Word (`.docx`) files. Bodha reads each note, compares the billed CPT, ICD-10-CM and visit level
(E/M, the evaluation and management code such as 99214) with what the note documents, and quotes the
sentence in the note behind every suggested change. Each note is then put in front of the right person:
ready to approve, needs a coder, a question for the provider, or a compliance decision. Approved claims
are exported for your billing system or sent to your clearinghouse.

Practice staff sign in at www.bodhaai.co. Bodha HQ staff sign in at admin.bodhaai.co. A provider the
practice invited signs in at www.bodhaai.co too and sees [their notes](#provider-signed-in); a provider
without an account answers through a secure link. How signing in works, and what
everyone shares, is in [Shared by everyone](#shared-by-everyone).

## Roles at a glance

| Role, as the app shows it | What it is for | Main screens |
|---|---|---|
| Admin | Runs the practice: setup, team, plan and security. Can also do every review and billing task | Today, Inbox, Upload notes, Review queue, Bulk audit, Compliance, Billing, Insights, Settings |
| Coder | Reviews notes, accepts or keeps each change, approves claims, and runs bulk audits and confirms their audit levels | Today, Inbox, Upload notes, Review queue, Bulk audit |
| CDI specialist | Clinical documentation integrity: finds what the note is missing and asks the provider | Today, Inbox, Upload notes, Review queue |
| Compliance | Decides on flagged and high-risk notes, runs blind audits and bulk audits, reads the access log | Compliance, Today, Inbox, Upload notes, Review queue, Bulk audit, Insights |
| Biller | Exports approved claims, sends them to the clearinghouse, reads payor remittances | Billing, Today, Inbox, Upload notes |
| Viewer | Follows the practice's figures and uploads notes; cannot open notes | Today, Upload notes, Insights |
| Organization admin | Looks after a group of practices: practices, people, combined billing, sign-in | The organization's Practices, Insights, Plan, Domains, Single sign-on |
| Platform admin (Bodha HQ) | Bodha staff who run the platform | Overview, Practices, Organizations, Spend, Usage, Activity log, Demo requests, Team, Security |
| Provider (signed in) | Answers questions about their own visit notes and signs the addenda, from their account | My notes, Inbox |
| Provider (no account) | The same, through the emailed link | Questions about visit notes, opened from the secure link |

Every staff role (all but Provider) can [upload notes](#uploading-notes), open [Help](#getting-help) and use their own
[Account page](#your-account-page); these, with appearance, signing in and switching practices, are
described once in [Shared by everyone](#shared-by-everyone). After signing in, billers start on
**Billing**, compliance on **Compliance**, providers on **My notes**, HQ on **Overview**, and everyone else on
**Today**.

## How a note moves

```mermaid
flowchart TD
    A["A visit note PDF arrives: Upload notes, watched folder, email or EHR connection"] -->|"Bodha reads it"| B{"Bodha places the note"}
    B -->|"codes match the note"| C["Ready to approve"]
    B -->|"codes need a change"| D["Needs a coder"]
    B -->|"only the provider can answer"| E["Questions to send"]
    B -->|"flagged, two or more levels too high, or high audit risk"| F["Compliance"]
    E -->|"Ask provider"| G["Waiting on provider"]
    G -->|"provider signs an addendum, Bodha reads again"| B
    D -->|"coder decides each change and approves"| H["Approved"]
    C -->|"Approve"| H
    F -->|"Ask for addendum"| G
    F -->|"Confirm or Keep"| H
    H -->|"Reopen, until exported"| B
    H -->|"Billing: export, send or download"| I["Exported"]
    I -->|"clearinghouse rejects the claim"| H
```

The five boxes in the middle are the lists the **Review queue** shows. A note is due 48 hours after its
day of service ends.

## Practice admin

The app calls this role **Admin**. You start on **Today**. Your sidebar holds **Today**, **Inbox**,
**Upload notes**, **Review queue**, **Bulk audit**, **Compliance**, **Billing** (tabs **Ready to bill** and
**Remittances**), **Insights** (tabs **Overview**, **Quality**, **Visit levels**, **Access log** and **Usage**) and
**Settings** (tabs **Setup**, **Team**, **Plan** and **Security**), with **Search** and **Help**.

You can do everything a [coder](#coder), [CDI specialist](#cdi-specialist),
[compliance](#compliance) reviewer and [biller](#biller) can do. This section covers what only admins do.

### Today and the first day

- A new practice shows a **Get set up** checklist on Today: **Add your providers**, **Add your payors**,
  **Choose the features**, **Invite your team**, **Set sign-in security** and **Choose a plan**. Each step
  has its own button; **Hide** puts the list away.
- The figures under **Waiting for review** (**Ready to approve**, **Needs a coder**, **Questions to send**,
  **Waiting on provider**, **Compliance**) each open the list they count. **Start reviewing** opens the
  first note up next.
- **Checks** shows **Level correct this week**: of the visit levels Bodha read since Monday (in the
  practice's time zone), the share that were level correct, with the count behind it ("41 of 50 visit
  levels"). **Level correct samples to check** and **Billed lower samples to check** count the sampled
  notes of open rounds that nobody has checked yet and open the queue on that colour, where the sample panel
  lists them. **Waiting on provider more than 2 days** opens **Waiting on provider** with **Asked: More than 2
  days**, ready for **Remind N**.

### Work only admins can do

- Assign notes to anyone, and reassign a note someone else holds. Coders and CDI specialists can only
  take an unassigned note (**Assign to me**) or give back their own.
- Void any note that is not being read, and **Restore** a voided note (both ask for a reason). Coders can
  void only notes Bodha has not read yet. A note with an open provider request must have the request
  cancelled first.
- Void a whole batch uploaded by mistake: in the **Review queue**, open the batch's **···** menu and choose
  **Void all N notes…**, which voids every note of the upload; or, on **Upload notes**, under **Recent uploads**,
  open the **···** menu of one provider's day and choose **Void batch…**. Then pick the reason (**Uploaded by
  mistake**, **Wrong provider or date** or **Uploaded twice**) and press **Void N notes**. Every note of the batch is voided as one note is, and kept; a
  note being read, already exported or with an open provider request is left alone and counted after the void,
  so you can deal with it and void it on its own. Before you void, the dialog says how many notes it will leave
  (already exported, being read or with an open provider request) and how many are approved; **Void N notes**
  counts only the notes that will be voided. Each voided note can
  still be restored one by one.
- A file that came by email, folder or EHR puts **Files are waiting to be split** in the inbox of admins and coders.
- A file that came by email, folder or EHR also waits when Bodha could not check all of it: it has more than one page
  and could not be read, or it is longer than about ten typed pages. Choose **Keep as one note** if it is one.
- A Word file is split at its page breaks. Without them, save it as a PDF from Word first.
- Correct a wrong split: void every note made from the file. The file returns to **Files to Split** on **Upload
  notes**, where you split it again. A voided note can be restored until its file is split again.
- In **Insights**, **Quality**: assign training sets (**Training**, **Assign training**), run an
  evaluation of Bodha's accuracy (**Evaluation**, **Run evaluation**, and **Add notes** to the evaluation
  set), and turn **Auto-approve** on for a provider under **Autonomy** once the provider is shown as
  **Eligible**. A note you reopen is not approved by Bodha until it is read again.
- In **Insights**, **Usage**: **Time per task** and **Stalls** show how long reviewing, the queue,
  uploading and billing export take for each role, and where people pause. Nothing about patients is
  recorded for these figures.
- In **Billing**, **Remittances**: set the **Appeal windows** for each plan type. A line whose plan type
  the file, the visit's payor and the payor list do not give gets the shortest window.

### Settings, Setup

The tab opens **Practice setup**, with a progress count and a list of sections marked **Complete**,
**Not complete** or **Needs attention**.

- **Practice details**, **Coding rules**, **Charge capture**, **Documentation rules**, **Compliance**,
  **Reports**, **Contacts**, **Patient registration** and **Software** are forms you fill in and **Save**.
  Bodha reads **Coding rules** and **Documentation rules** with every note: each code named in **Common
  codes** (for example 99497, G2211, 96127) is checked on every note and shows as a change to add when the note
  supports it but the claim does not bill it; the modifier rules, coding preferences and documentation
  policies guide the review where the coding rules leave a choice, never against them.
- **Providers**: **Add provider** or **Import** a CSV file. Each provider has a name, credential,
  specialty (chosen from a searched list that also finds a specialty by what it covers, such as nail care), NPI (the 10-digit National Provider Identifier), **Usual place of service**, **Usual payor**
  and **Send questions by** (email or text), and an **Active** switch; **More** holds the last name, first
  name and suffix that claims carry (a claim shows **Missing information** until the last and first name are
  set) and credentialing details; it opens by itself for a provider without them. An import may give them in
  `last_name`, `first_name` and `name_suffix` columns. A provider without an NPI shows **Add NPI**. **Remove**
  on a row takes a provider who has no notes yet off the list (one added by mistake frees its place on the
  plan at once; Bodha keeps the record);
  a provider with notes is made inactive instead and keeps every note. The count beside **Providers** counts active providers, and
  inactive ones are listed last. The **Sign-in** column offers **Invite to sign in** for an active provider
  with an email: they get an email to set a password and then sign in to see their own notes
  ([Provider signed in](#provider-signed-in)); a provider who already has an account accepts on their
  Account page instead. The column then shows **Invited** with **Resend invite**, or
  **Signs in** with **Reset two-step** (they set it up again at their next sign-in); **Remove sign-in**
  (confirmed) ends it. When the provider's email was changed after the invite, the column also shows
  **Different sign-in email** with the address they sign in with, where their reminders go once they
  sign in. Making the provider inactive or removing them ends
  the sign-in too, cancels the questions still open for them, forgets their remembered devices, and stops
  every link they were sent from opening. An email that already signs in to the practice, as a team member or another provider,
  is refused. Provider accounts do not use seats and are not listed under Team.
- **Insurance payors**: the **Payor list** (**Add payor** with the payor ID, plan type and claim filing
  code). Only active payors can be chosen at upload.
- **Specialty Presets** (shown once Bodha has it on for your practice): choose a specialty on the left to see
  its codes and rules, each rule with what the note needs and its source. **Edit preset** changes them,
  **Start from scratch** begins an empty list, and **Restore preset** brings Bodha's list back. **New rule**
  takes plain words and shows the question Bodha will ask; yes always flags the note. **Applies to** keeps a
  separate list for one provider, and **Use practice list** ends it. Bodha looks for the codes on that
  specialty's notes and suggests one the note supports and the claim lacks. The rules start checked in each bulk audit of
  a provider with that specialty, under **Specialty Rules**, where you can uncheck one for that audit.
- **Payments**: **Charges** (**Add charge** or **Import**) gives the charge for each CPT or HCPCS code,
  which claims sent to a clearinghouse need.
- **Features**: choose which features Bodha runs and **Save features**. A feature your service tier does not
  include is off and cannot be switched on, with the tier that includes it beside it. **Review workflow**
  holds **Ask the provider to accept a lower visit level** (on to begin with), **Ask the provider to approve
  a higher visit level** (off), **Sample of level-correct notes** (5%) and **Sample of billed-lower notes**
  (10%), each chosen as **2%**, **5%** or **10%**, or **Other** to type any whole number from 0 to 100,
  **Pass mark** (95%), and **Count the practice coders' rows: multiple morbidities, medication review, IV
  fluids, referral and wound debridement** (on: the practice coders' conventions, not the AMA table; multiple
  morbidities count as High problems only for three different conditions each with its own change of
  treatment, order or transfer at a nursing facility or hospital visit, and the wound row only for four or
  more chronic wounds debrided sharply to bone); see
  [Sampled approval](#sampled-approval). **Assign new notes to coders automatically** (off to begin with)
  gives each note Bodha has read, as it becomes ready, to the active coder with the fewest open notes, taking
  turns when they are level. **Coders** under it (folded; **All coders** or "2 of 5 coders") lets you switch
  off coders who should not get notes. Bodha never assigns a note for compliance; a note of a bulk audit is assigned
  counting only the coder's open notes of that project; it never changes an assignment someone made by hand
  (taking a note back to nobody included), and each assignment shows in the note's **History** by Bodha. Under
  **Repeat visits** (admins change it; everyone in the practice can see it), each row is a window such as
  **4** visits within **7** days. Bodha checks every window on every note: out of the box 4 visits in 7 days
  (more than three a week), 6 in 30 days and 10 in 90 days, with Cardiology not checked. **Add window** adds a
  row (up to five, 1 to 365 days and 2 to 50 visits, each window with its own days), **Remove** takes one
  away, and with no rows repeat visits are not checked. **Specialties not checked** takes one name per line
  (Cardiology, or Surgery, General); a provider with one of those specialties, in any case, is never checked.
  A hospital inpatient visit (place of service 21) is not checked against windows of 7 days or fewer,
  because daily rounds are routine, unless **Include hospital rounds** is on. Nursing facility visits are
  always checked. **Save**
  keeps the change and checks the notes still waiting again, so a removed window or a skipped specialty
  clears their repeat visit risks. **Copied text window** shows how far back Bodha looks for copied text:
  your longest window, at least 60 days and at most 180 (90 days out of the box). It changes for notes read or
  edited after you save; copied text risks already on a note keep the counts they were raised with.
- **Rules** (admins): the practice's own rules for every bulk audit. Type or **Dictate** what Bodha should look
  for and press **Turn into rules**: each rule is a yes or no question about the note, with the billed codes it is
  limited to when you named them, or a missing required element. **Approve**, **Edit** or **Remove** each rule,
  exactly as in a project ([Bulk audit](#bulk-audit)). Every approved rule is added, checked, to each new bulk audit
  and to every open one; editing or removing it changes or removes it in open audits, and a closed audit keeps the
  rules it closed with. While open audits are judged again with a change, the list says **Updating rule results**. A
  question added to an open audit is not asked of the notes it has already read, so it shows how many of them are
  not checked. Coders and compliance see the practice's rules in each audit but cannot change them here.
- **Facilities**: list the nursing facilities, hospitals and other places your providers visit, with
  their address and NPI, and your laboratory's CLIA number. Claims take them from here. The ZIP code
  needs all nine digits, like 60540-1234.
- **Clearinghouse**: connect your clearinghouse for 837P claim files. Choose **Mode** (Test or
  Production) and how **Claims go by** (**SFTP** or **Portal upload**). For SFTP, fill in the host and
  sign-in, **Read host key**, then **Test connection** and **Save**. Once saved, **Responses checked**
  shows when Bodha last looked for clearinghouse responses and, if something went wrong, what it was.
  Before the first claim file, fill in **Practice details** (legal name, EIN, group NPI, street, city,
  state, ZIP+4, phone and billing contact), give each payor its payor ID, add a charge for every code you
  bill, and give each provider an NPI. Billing lists what each claim still needs.
- **Automatic intake** has two ways for notes to arrive without anyone opening Upload notes:
  - **Email**: **Get an address**, add **Allowed senders** (an address or a whole domain; a public mail
    domain such as gmail.com can only be allowed address by address), and **Send a test**. Every message
    received is listed, with the reason when it was refused (for example **Sender not allowed** or
    **Sender not verified**). A file is accepted only when Bodha can read the provider and date of
    service from the note with confidence; a scanned note's pages are read first. When Bodha cannot read
    a file at the moment, the message waits and Bodha tries again for about an hour; the message is
    listed once it is read. A file Bodha still cannot read is refused as **Bodha could not read the file;
    send it again later**.
  - **Watched folder**: Bodha's team sets the folder up with you. Turn on **Read dropped notes**, choose
    the **Place of service** and **Visit type**, and map each **Provider folder** to a provider (**Add
    folder**). Files go in the provider's folder, inside a folder named for the date of service, and are
    read about once a minute. A file Bodha cannot read at the moment stays in the folder under its own name
    and is read at a later check.
- **EHR connection**: Bodha pulls signed visit notes from your EHR over FHIR, the standard way EHRs share
  records. **Create key**, give the EHR vendor the JWKS URL and Key ID shown, then fill in the FHIR base
  URL, client ID, scopes, **Note types** and **Start date**, **Save** and **Test connection**. Bodha
  checks for new notes at most every 15 minutes. **Pause** and **Resume** stop and restart pulling.
  **Recent pulls** and **Documents** show what arrived and why anything was refused (for example **No
  provider with this NPI**, or **Too large (52 MB, limit 40 MB)**). A pull that reaches 200 documents, 200
  result pages or ten minutes says so (**Continues next pull: Stopped at 200 documents**) and the next pull
  carries on.
- **Quality measures**: keep the **Standard list** of CMS quality (MIPS) measures or choose a **Custom
  list**. Under **Your measures**, **Add your own** describes a measure the practice tracks: when a visit
  is in scope, when it is out of scope, what the note must document, and up to four codes to report when
  met and when not met. **Edit** saves a new version; **Retire** ends it. These appear on the note review
  as **Practice measure**.

Notes from email, the watched folder and the EHR connection appear in **Recent uploads** like any other
upload. For email and the watched folder, each note's payor is the one the note names clearly, else the
provider's usual payor; notes from the EHR take the provider's usual payor.

### Settings, Team

- **Invite** opens **Invite your team**: a name, email and role for each person, **Add person** for more,
  then **Send invites**. A person who already has a Bodha Assure account gets an email to accept or
  decline on their Account page; anyone else gets an invite to choose a password, and choosing it joins
  your practice. Until a person joins, the list shows **Invited** with the name you typed and no two-step
  status or last activity; an account that already exists keeps its own name once it joins. The subtitle
  shows seats used.
- **Show** filters the list: **Everyone**, **Coders**, **Specialists**, **Compliance**, **Billers**,
  **Admin & viewer**. Change a role in the **Role** column.
- **More** for a person: **Activity**, **Reset two-step**, **Resend invite**, **Send password reset**,
  **Block**, **Unblock**, **Remove**. Someone still **Invited** has only **Activity**, **Resend invite** and
  **Remove**.
- A practice sends at most 100 invites, resent invites and password resets an hour, and one address gets at
  most 10 of them a day; past that the page says "Too many attempts. Try again in N minutes." Provider sign-in
  invites and an organization's **Add person** count the same way.
- **Join requests** lists people who asked to join from your email domain: **Approve** (with a role) or
  **Decline**.
- **Email domains**: claim your email domain, prove it with a DNS **TXT record** (**Check DNS**) or an
  **Admin address** (**Send email**), then set **Joining** to **Off**, **Ask to join** or **Join
  automatically**, with the role new people get.

### Settings, Plan

The tab opens **Plan and billing**: the current plan, its standing (**Trial**, **Active**, **Payment
due**, **Ending**, **Canceled**, **Ended**), renewal or end date, and active providers and users. Below
it, **Service tier** shows your plan (**Complete** or **Enterprise**, or **Coding** if your practice is
still on it), the rate **Per chart**, the **Charts read** this month and **This month**'s amount, with each
billed chart at its rate when it was read.

- A paid practice pays per chart read. **Complete** is $0.50 a chart with every feature: visit level,
  diagnoses, feedback for providers, audit risk, quality measures (MIPS) and risk adjustment (HCC).
  **Enterprise** has the same features at a rate per chart arranged with Bodha for larger groups; ask with
  **Contact sales**. A practice still on **Coding** keeps $0.20 and its features until it moves. Each note
  counts once, the first time Bodha reads it, and the month's charts are charged at the end of the month.
- **Subscribe** pays by card. A practice still on **Coding** first picks its **Service tier**: **Coding**
  (selected, at $0.20) or **Complete**. When PayPal is offered, **Pay with** chooses **Card** or **PayPal**;
  with PayPal you approve saving your PayPal account and Bodha charges it at the start of each month for the
  month before. A practice paying on **Coding** sees **Move to Complete**: charts read from then on are
  charged at $0.50, and features stay as they were until you switch them on under **Features**. If Bodha
  arranged your rate, the **Enterprise** card shows it, the page says so, and only Bodha changes it.
  **Manage billing** opens the card and invoices page; **Cancel at period end** stops renewal; **Contact
  sales** sends a message to Bodha.
- During a trial, the other pages show **Your trial ends in N days** with **Choose a plan**. If a payment
  fails it shows **Payment failed. Access continues until** a date, with **Update payment**. **Hide until
  tomorrow** puts the banner away for the day. Only admins see these banners.
- If your practice is billed with its organization, the page shows **Billed through** the organization
  instead, and the organization admins manage the plan.
- When the plan ends, admins can still sign in but only **Settings**, **Plan** opens, with **Your
  practice's plan has ended**, until a plan is chosen. Other roles cannot sign in until then, except the
  admins of the practice's organization ([Organization admin](#organization-admin)).

### Settings, Security

- **Two-step verification required for**: the roles that must enter a six-digit code at sign-in. New
  practices start with Admin, Compliance and Provider.
- **Sign out after inactivity**: 15 minutes, 30 minutes, 1 hour, 4 hours, 8 hours, 1 day or 7 days (the
  default).
- **Keep the access log for**: 7 to 10 years.
- **Single sign-on** connects your identity provider (SAML) so staff sign in with their work account.
  Copy the **Entity ID** and **Reply URL (ACS)** or **Download metadata** for your identity provider,
  then add its metadata, choose which **Domains** verified by DNS use single sign-on, whether to **Create people
  on first sign-in** and the **Role for new people** (never Admin), **Save**, and **Test sign-in** (it tests
  what is saved, so it waits until your changes are saved). **Require single
  sign-on** turns off passwords for those domains except for the **Break-glass admins** you name. **Turn
  off single sign-on** removes it. It opens your practices only: someone who also works at another practice
  signs in to that one with their own password, Google, Microsoft or Yahoo, and sets up two-step verification
  from there too. An admin you take off the break-glass list is signed out and then uses single sign-on.

### What admins cannot do

- Reopen a note once it is exported or its claim file is sent (a claim the clearinghouse rejects comes back
  and can be reopened).
- Void a note while Bodha is reading it.
- Decide a compliance note they flagged themselves.
- See another practice without holding a role there (see
  [Working in several practices](#working-in-several-practices)).

## Coder

The app calls this role **Coder**. You start on **Today**. Your sidebar holds **Today**, **Inbox**,
**Upload notes** and **Review queue**, with **Search** and **Help**.

### Today

**Start reviewing** opens your next note: the first one assigned to you, else the first unassigned one.
When there is none it opens the queue on **My work**. The lists waiting for review come
first, then **Up Next**, the notes due soonest, and **Being Read**, then the counts by visit level and the figures. The
screen brings itself up to date while notes are being read. **Checks** counts the sampled notes waiting to be checked
in each colour and opens the queue on that colour's sample panel (compliance sees the same).

### Review queue

- **Group by** picks how the queue is folded: **Visit month** (the default), **Visit week** or **Upload**. A month
  is named "November 2026"; a week runs Monday to Sunday and is named by its days ("Nov 16 – 22, 2026", "Nov 30 – Dec
  6, 2026", "Dec 28, 2026 – Jan 3, 2027"). Each month or week shows how many notes it holds, how many are ready,
  still being read or could not be read, and the queue's title says how many notes are in how many months, weeks or
  batches. The newest month or week is open and the others are folded; press one to open it, press the open one to
  fold it. **Review this month** or **Review this week** opens the first note of it that is ready to review. The
  **Batch** filter works under every grouping; when it leaves nothing the queue says "That batch has no notes in
  this view". The queue keeps your grouping the next time you open it, also from a link on **Today** or **Upload
  complete**. A note opened from a month, a week or a batch keeps to it: **Next** and **Previous** move inside it and
  the way back returns to it.
- Under **Upload** the queue is grouped by **batch**: each upload is one batch, named after the person who uploaded it and the
  day ("Casey's batch · 14 Dec", then "Casey's batch · 14 Dec · 2" for their second upload that day), and notes Bodha took in by itself make one batch a day for each way they came
  ("Email intake · 14 Dec", "Watched folder · 14 Dec", "EHR pull · 14 Dec"). Notes from before batches are under
  **Earlier notes**. Each batch's row shows how many notes it holds, how many are ready, still being read or
  could not be read. One batch is open and the others are folded: the one you came back to from a note, else the
  newest batch with a note ready. If the batch you came back to has no notes under the filters you have on, no
  batch is open and the queue says so. Press a batch's row to open it; press the open one to fold it.
- **Review this batch** opens the first note of that batch that is ready to review. The batch's **···** menu
  offers **Rename batch** (to the person who uploaded it, admins and coders) and, for admins, **Void all N
  notes…** (see [Work only admins can do](#work-only-admins-can-do)).
- **Suggested** starts with the visit code Bodha supports, in a dark chip, then the other codes, with the
  estimated change under them.
- A note that could not be read says **Couldn't read** and why ("timed out"); **Read again** sends it to be read
  again.
- From a note, the link at the top of the note takes you back to its place in the queue: its month ("‹ November
  2026"), its week ("‹ Nov 23 – 29, 2026"), or under **Upload** its batch ("‹ Casey's batch · 14 Dec").
- **Show notes** picks a list: **All**, **Ready to approve**, **Needs a coder**, **Questions to send**,
  **Waiting on provider** or **Compliance**, each with its count.
- **Views**: your built-in view is **My work** (notes assigned to you). **Save view** keeps the current
  filters under a name; **Saved views** deletes one.
- Press anywhere on a row to open its note. Tick a row to select it, and hold Shift to select every row between the
  last one ticked and this one. J and K, or the arrow keys, move between rows, X ticks one and Enter opens it.
- On a phone the filters sit behind one **Filters** button that says how many are on. A queue your filters leave empty
  offers **Clear filters**. While the queue loads again its rows stay in place, dimmed.
- Filters: **Search**, **Visit level** (**Every level**, **Level correct** in green, **Billed lower** in
  orange, **Billed higher** in red, each with its count), **Provider**, **Assigned** (**Anyone**, **Mine**,
  **Unassigned**), **Batch** (**Every batch**, or the batch to open; a saved view keeps it) and **Sort**
  (**Due date** or **Dollar impact**). Each row shows its colour under the
  status, and Today counts each colour under **By visit level**.
- **Review next** opens the first note ready to review in the open batch. In **Ready to approve**, **Approve
  all N** approves every note on the open batch's page whose codes match the note; a note that has left **Ready to approve** since
  the page loaded is counted as left for review one by one.
- Tick notes to act on several at once: **Approve N**, **Assign to…** (to yourself), **Void N** (notes
  Bodha has not read) and **Clear**. **Undo** in the message puts approved notes back.
- **Level correct** and **Billed lower** show the sample panel; see [Sampled approval](#sampled-approval).
- **Read N again** sends notes that could not be read to be read again. **Remind** on a note waiting on
  the provider sends them a reminder, at most once a day.
- In **Waiting on provider**, **Asked** narrows the list to **More than 2 days**: notes whose request was
  first emailed more than 48 hours ago and is still open, the ones to chase within the day. Tick them (or
  any notes waiting on the provider) and **Remind N** reminds each one's open request. A provider with
  several ticked notes gets one email for all of them, and a request emailed within the last day is left
  alone; the message above the list says how many were reminded and how many were skipped.

### Reviewing a note

The note opens with a header naming the patient, the visit and where the note stands, the **Visit note** on
the left, its sentences marked **Supported**, **Needs detail** or **Not supported**, and the findings on the
right. The note and the findings scroll on their own, so neither loses its place; on a narrow screen they
stack. As you scroll either one, the header folds to a single line with the patient's name and where the note
stands; it opens again when you scroll back to the top, or with **Show note details**. Every marked sentence belongs to a finding in the tab you are on. Click a mark (or Tab to it and press
Enter) to open the finding beside the words, with **Show in findings** to jump to it; a folded row opens by
itself. The other way round, each finding lists its **Evidence in the note**, tinted as in the note; click a
quote to mark it in the note.

The Visit note shows the original **PDF** with the marks drawn on its pages; **Text** shows the words Bodha
read from it instead, and this device remembers your choice. Above the pages: **Zoom out**, the zoom,
**Zoom in**, **Fit width**, the page you are on ("Page 3 of 5") and **Open in new tab**. Addenda follow the
PDF. When the PDF's pages split a quoted sentence (two columns, a table, a page break), the pieces found on
the page are marked with a dashed line along their top and open the same finding. When too little of a quote
can be found, "2 quotes could not be placed on the PDF" lists it; click one to see it marked in the text. A scanned page carries no words of its own, so Bodha
reads its words from the image within a minute of reading the note, and the marks then show on the scan as
on any PDF; a scanned page Bodha cannot read keeps its quotes in that list. Until a scan's words are read it
says "This PDF is a scan, so highlights show in Text view". Bodha reads the first 20 scanned pages of a PDF; past
them the view says which were not read, for example "Scanned pages 21–48 not read for highlights", and their
quotes stay in the list. If the PDF cannot be shown, the note opens as text.

Bodha reads the PDF itself as well as its words, so handwriting, tables and pictures are read too. A scanned
page inside a typed note (a faxed page, a signed form) is read word for word, its words are added to **Text**
where the page falls, and findings can quote them. A picture alone (a wound photo, a marked body diagram) never
sets a code: what it shows counts only when the provider wrote it, and at most it is raised as something to
document. Words in a picture on a typed page are read but cannot be quoted. Bodha reads up to 120 scanned pages
of a note before reviewing it; a longer scan is not reviewed and says how many scanned pages it has.

The findings have four tabs (Overview, CDI, Audit readiness and To fix), with **History** at the end of the row:

- **Overview** starts, while anything waits, with **Needs a decision**: one line for each item to
  settle first (a missing reason, an item compliance sent back, a billed code Bodha could not confirm, a
  critical audit risk while compliance holds the note, and every code change nobody has decided yet, which
  approving would otherwise accept as Bodha proposed it), with where it lives. Click one to open its tab and
  row with the item in focus; a critical audit risk scrolls down to **Audit readiness** on the same page, and
  a billed code Bodha could not confirm opens **Billed codes** on **CDI**, where you correct it. A code that is
  no CMS code for the date of service, or a procedure code Bodha questions without a code to put in its place, can
  instead be kept: press **Add reason** on its row under **Changes**.
  A drug, lab or vaccine code the physician fee schedule does not price is shown for information and never
  holds approval. A tab holding such an item carries a small orange dot. When another note Bodha has
  read is the same visit (the same provider and date of service, and the same patient in both readings and both
  names), the card first says **Same visit as** and names that note, with a link to it. A note that is being read
  again (a replaced PDF, a provider's addendum, **Read again**) does not count until Bodha has read it; then both
  wait again. The note waits in **Needs a coder** as "Same visit as another
  note" and cannot be approved, alone, in bulk or in a sampled round, until someone decides: an admin voids one
  of the two notes, or you press **Separate visits** and give the reason (two real visits that day). The
  decision clears both notes and is kept in **History** with who made it and why. Then it leads with the
  **Suggested code** in large figures and, beside it, **Coded by provider**: the code the provider billed, where
  it came from (**From the upload** or **Read from the note**) and the estimated difference. A visit with no
  billed visit code says **No billed visit code**; when the claim bills a procedure, the suggested visit is not
  added until you accept it, and accepting adds it with modifier 25. One line gives the verdict: **Level correct** (green), **Billed higher** than the
  note supports (red), **Billed lower** (orange) or **Could not confirm** (grey), with the decision making it
  rests on. **Why 99309** follows: Bodha's reasoning in one sentence, then one row for each table of the
  decision-making grid, named as your coders name them (**Number and Complexity of Problems Addressed**,
  **Amount and/or Complexity of Data to be Reviewed and Analyzed**, **Risk of Complications and/or Morbidity
  or Mortality of Patient Management**), each saying on the row whether the component the billed level needs
  is **Required component present**, **Required component absent** or **Not required**, and the level it
  reached. The three rows are open: each shows every item Bodha counted, with its quote, and every item it did
  not count, with why; the coders' checklist for that table (Table A problems, Table B data, Table C risk) shows **Yes** or
  **Not mentioned** for each line when the reading carries it. **What 99310 needs** opens with the coders' recommendation ("Documentation supports only Low
  MDM – 99308. To meet Moderate MDM, document: Table A ... and/or Table C ...", the tables still short) and
  the next level's needs, and **Rules and alternatives** the rules, quotes and other codes considered; both stay
  folded until you open them. A ladder then shows every level of the visit's family (the
  billed code's; the suggested code's only when nothing billed has one), the billed level ringed and named
  **Coded by provider**, the suggested level filled, and three meters show each table against what the billed
  level needs. **Changes** (every change to the billed codes: the visit level, a code to remove or replace, a modifier,
  a billed code Bodha could not confirm and the visit code the note states when the claim bills another,
  saying how many wait), **Evidence in the note** (the
  quotes and the table of what the billed level needs against what the note shows) and a **Comment** box for
  the note follow. A note of a bulk audit project with approved rules then shows **Rules**: each rule with
  **Flagged** (a red dot), **Not checked**, **Met** (a tick) or **Doesn't apply** (the visit is outside the rule's
  billed codes), in that order, and under a rule the words of the note its answer rests on, with **Show in note**
  to mark them in the note. A flagged rule is also listed under **Needs a decision**, after the items that hold
  approval; it does not hold approval or mark a tab, and clicking it scrolls to **Rules**. **Audit readiness**
  closes the tab, open: the compliance score as a ring with the highest
  audit risk, the **Required elements** ticked or crossed (with **ROS minimal · 0 systems** beside a review of
  systems that covers one organ system or none, **ROS not by system** beside a fuller one not written system by
  system, **Exam: 2 systems** beside an exam of one or two systems, **Exam is vitals only** beside an exam of vital
  signs alone and **Exam not by system** beside a fuller exam not written system by system, as Gemini judged them
  when it read the note; a section the note does not have, or one whose layout Gemini did not judge, gets nothing), the **Findings and risk areas** (each a row that opens to its recommendation), and the **Coding
  checks** and **CMS documentation** folded with how many pass. The visit level check is Bodha's own line, and
  audit wording never states a level other than Bodha's or says upcoding or downcoding (it says billed higher
  or billed lower). The same section is also its own **Audit readiness** tab, between CDI and To fix; old links open that tab.
  Section headings (Why, Changes, Audit readiness and the headings of CDI and To fix) are dark purple and bold.
- **CDI** opens with **Medical necessity** (**Met** or **Not met**) and the **CDI score** in large figures,
  then **MEAT**: one row per condition with its code, four small marks, **M**, **E**, **A** and **T** for
  Monitor, Evaluate, Assess and Treat (a tick when the note documents it and Bodha found the quote in the
  note, a cross when it is not documented, an orange dash when the quote could not be found in the note, so
  it does not count), and **Met** or **Not met**. Click a condition to see the sentence Bodha wrote and each
  element's quote; click a quote to mark it in the note. The marks never change a billed diagnosis's
  suggestion; a documented diagnosis the claim does not bill is offered with **Add** only when Assess and one
  of Monitor, Evaluate or Treat have a tick, and otherwise becomes a question for the provider, so Bodha
  never adds or approves it on its own. Notes Bodha read before the marks existed show the sentence only. Then the **Specificity gaps**,
  each with its priority, opening to the code change, the quote and the wording. Then **Documented, not
  billed**: the codes the note documents and the claim does not bill (diagnoses, add-on codes) with **Add** or
  **Skip**, and how many wait for a decision; J and K move through them. Then **Guidance** and **Claim checks** (**Same-day
  claims**, **Same day** and **Billed codes**), open, and the rows **Code linking**, **Risk adjustment** (only
  when the practice checks HCC; its suspected conditions are decided here), **Quality measures** and
  **Supported codes**, open too. A visit outside 2026, the year of the CMS quality measures Bodha holds, is
  not checked for them, and **Quality measures** says no CMS specification is loaded for that year.
- **To Fix** lists only what is missing, under **Missing From Note**: one row for each item, with what kind it is
  (**Required**, **Medical Necessity**, **MEAT**, **Specificity** or **Finding**) and why it is listed. Something the
  note already meets is not listed. The checkbox on a row keeps the item in the request; clear it to leave the item
  out, and it stays out when you come back or send other questions. Open a row to see the question the provider will
  read and the quotes behind it. **Items** and **Message** switch between the rows and the message as the provider
  reads it. An item already sent says **Asked**, and Bodha never asks it again.
  - The visit code card shows here only when the claim has no visit code or Bodha suggests another one. With none on
    the upload or in the note, **Add billed code** opens **Billed codes** on **CDI**; when the note states a code
    Bodha has not taken yet, it says so beside **Read again for the code in the note**.
  - **Notes**, folded, holds the conditions whose documentation is not complete and Bodha's **Suggested Assessment
    and Plan**, marked **Written by Bodha**.
  - The requests already sent follow under **Sent to Provider**.

A tab with nothing in it is not shown, and links to the old findings filters open the nearest tab.

In the claim bar **Approve** with the visit code the claim will carry (or **Confirm** for compliance) is the main button and **Ask for
addendum** beside it counts what will be sent. On a screen narrower than 1,024 pixels the note and the findings show one at a
time: **Note** and **Findings** switch between them, a quote opens the note at its words, and a button there leads
back to the finding. On a phone the claim bar is one row: **Claim** unfolds the
claim's codes and the estimate, **···** holds **Flag for compliance**, and the two main buttons sit side by
side.

**Evidence in the note** gives a row each for the three decision-making tables and **Time**: what the billed
level needs, what the note shows, the quotes Bodha found in the note for it, and, as the practice's coders mark
each table, **Required component present**, **Required component absent** or **Not required** (two of the three
decide). Click a quote to mark it in
the note, on the PDF or in the text. Bodha counts only what it finds in the note's own words, and
conservatively: a problem counts when the assessment evaluates it at this visit (its status, a finding, a
test, a decision or a change) or it has a plan of its own, never as a bare name in a list or when another
professional manages it; a drug counts when the note names it, brand or generic, with its decision today and
its effect; a diagnosis Bodha found supported but the reading did not list as a problem shows as **not listed
as a problem** and does not count; the
facility's own nursing notes are not outside records, and time counts only as a total for the date of
service. When it cannot confirm a level from the note, it says so rather than guessing. For a visit billed
higher than the note supports **What 99310 needs** opens with the coders' recommendation, the tables still short, and Bodha
adds neutral questions for the provider about the missing parts. A higher level is offered only when every
part of it is in the note, or a total time for the date of service that Bodha found in the note and not in other
patients' notes, and never more than one level above the billed code; it stays
at the billed code until you accept it, and a time add-on such as 99417 that needs the higher level waits with it. If that add-on is
already billed, Bodha suggests removing it unless you accept the higher level. Each table's row also lists quotes Bodha could not find and items
that did not count, with why. When Bodha's own reading of the note gave a higher level than its checks allow, it says
which check brought it down: the verified decision making, the verified total time or the billed-code review.

1. For each change choose **Accept** or **Keep** (**Add** or **Skip** for a diagnosis documented but not
   billed). Keeping a billed code that Bodha would change asks
   for a reason. **Why** on a finding shows the rules it rests on with their source (the AMA E/M guidelines,
   the ICD-10-CM Official Guidelines, CMS manuals), the quotes, the other codes considered and why they lost,
   and what documentation would change it. **Accept all supported**, beside **Supported codes** on **CDI**,
   accepts every supported code at once (Shift+Y from any tab). The **Claim** bar at the bottom updates as you decide, with the **Estimated
   Medicare national** amount.
2. When the practice checks CDI, **Suggested assessment and plan** (**Written by Bodha**), under **Notes for
   the provider** on **To fix**, is the note's assessment and plan rewritten from what the note says, each
   missing detail in brackets, with **Copy**. It is there to teach; Bodha never sends it to the provider.
3. When the upload has no billed codes, Bodha takes the visit code the note states ("CPT coded: 99214", or a
   code after the provider's signature); it never takes a number after a record, bed or address word, an
   unchecked box, or a code for another visit, and never guesses between two codes. A code read from the note
   is never approved by Bodha on its own or sampled in a round: a person confirms it. Replacing the PDF reads the
   new note for its code again.
4. **Billed codes**, **Edit** corrects what was billed (with a reason); when the new visit code belongs to
   another visit type (an initial instead of a subsequent visit, say) Bodha changes the visit type and reads the
   note again, unless someone chose the visit type by hand. **Comment** starts a thread on a
   finding or the note, and naming a colleague tells them in their Inbox. **History** shows every reading,
   code revision, decision, question and export.
5. The note's tools: **Assign to me** or **Unassign**, **Visit type**, **Payor**, **Read again with this
   payor** (when the payor changed after the read), **Read again** (when Bodha's reading has improved since
   this note was read) or **Read again for the code in the note**, **Original Word file** (only for a note that arrived
   as `.docx`: the file as it was sent), **Defense packet** (a PDF of the evidence for an audit) and
   **Void note**. The top bar has **Review queue** to go back, **Original PDF** and **Replace
   PDF** (for an amended note). Next and Previous follow the queue as you left it: the same filters,
   sort and page, on into the next page; going back, and voiding a note, return you to the same place.
6. **Approve**. The first time, Bodha asks you to add your signature (**Approving needs your
   signature.**). The message **Approved** with the patient's name has **Undo**, and the next note opens.

**Claim checks** lists what a payor will not pay as billed: NCCI pairs and units, the payor's own rules, an initial nursing facility visit already billed in the same stay (with the subsequent code to bill unless the resident was readmitted), two visits for one patient on one day, an initial nursing facility visit with another visit the same day, a visit code that does not fit the place of service, transitional care billed with its own visit, a manifestation diagnosis listed first and Excludes1 pairs. A resident seen by video is coded in the nursing facility family, not as an office visit. Prolonged time is checked for every visit code that has one: 99417 and 99418 for most payors, G2212, G0316, G0317 and G0318 for Medicare.

When the note needs something only the provider can say, see [Asking the provider](#asking-the-provider).
When it looks risky, **Flag for compliance** with a reason sends it to the Compliance list, and
the next note opens.

An approved note shows **Approved** with **Reopen** until it is exported. A note Bodha could not read
shows **Read again**. A note read without its visit level shows **Bodha could not read the visit level.** with
**Read again** above its findings, goes to a coder headed **Visit level not read** and is never approved
automatically; read it again, or keep the billed level with a reason.

**Audit risk** can hold copied text: "This assessment and plan also appears in 8 other patients' notes by
Elena Varga since 3 Nov 2026" when the provider used the same passage for three or more patients within
the practice's copied text window (see **Copied text window** under Repeat visits), "carried forward unchanged from the patient's 2 previous visits" when a history or assessment
repeats across the patient's last three visits, and "This time statement appears word for word" when the
same total-time statement, minutes included, is in three patients' notes; the statement is the one the review
quoted, and only when the note holds the quote. The passage is marked in the
note as **Needs detail**. Check that it describes this visit; the risk is High or Medium and never sends
the note to Compliance by itself. These risks are labelled **Copied text**.

**Audit risk** labelled **Repeat visits** reads "Seen 4 times in 7 days for R42 with the same plan" when the
provider saw the same patient for the same first billed diagnosis at least as many times as one of the
practice's repeat visit windows names, counting this visit, and the assessment and plan is the same as at
the previous of those visits. The assessment and plan is marked in the note. The risk is Medium and never sends
the note to Compliance by itself: check that the note shows why this visit was needed, and use **Flag for
compliance** when it does not. A plan too short for Bodha to compare, a voided visit and a visit by another
provider never count. When an earlier visit is read later, or its billed codes change, Bodha checks the later
visits still waiting again, so the order the notes are read in does not matter; the note's history then shows
**Repeat visits checked again**.

**Audit risk** labelled **Outside AI tool** reads "Signs this note was drafted in an outside AI tool" (High)
when the read judges that the note was written in a public AI chat tool such as ChatGPT. A printed header or
footer naming the tool or its web address counts, and so does the chat's own wording left in ("Certainly! Here
is...", "I hope this helps"). Markdown or em dashes count only together with another sign. A note that only
talks about AI, or comes from the EHR's own templates, dictation or scribe, does not count. The finding is
raised only when the words that show it are found in the note, and those words are marked. It never sends
the note to Compliance by itself; Compliance sees these notes by provider under **Copied text**.

Copied text, repeat visits and outside AI tools belong to the audit feature under **Features**: with it off,
Bodha raises none of them. A note with any of these risks is never approved by Bodha on its own or sampled in a
round, so a person
opens it.

### Asking the provider

1. The claim bar always shows **Ask for addendum** (key `q`) beside **Approve**, counting what **To fix**
   includes. Leave out on **To fix** whatever should not go.
2. In the dialog, edit each question's wording and untick any you do not want to send. The other items from
   **To fix** are already written as questions, in words for the provider without codes, levels or money, at
   most ten at a time (the dialog says how many more wait for the next request); edit or remove them. Under the
   medical necessity item the dialog shows what Bodha found weak, which goes with it. An item
   you edit still counts as asked; one you remove is left out. **Add a question** lets you write more, up to ten
   written questions in all (a note with
   nothing to send opens with one ready to write); the provider answers those in their own words. Under each one you may pick a **quote from the
   note** (a finding's evidence, or text you selected in the note before opening the dialog) so the
   provider sees what you are asking about. Questions stay neutral: Bodha refuses one that mentions
   payment or names any code (CPT, HCPCS or ICD-10-CM), or speaks of billing, coders, coding, visit levels
   (such as "level 4"), complexity, audits, CMS, denials, insurers, modifiers or payers, whether you wrote
   it, reworded one of Bodha's questions or send one as Bodha wrote it (edit it, then send), and the same
   question twice on a note while it is waiting or answered without new documentation.
3. **Send by** **Text message** or **Email**; both carry a **Secure link**. Text message is offered only
   when the practice can send texts.
4. **While waiting**: **Hold the claim until answered** or **Allow approval before an answer**, then
   **Send**. A held note is done for now, so the next one opens; one you may still approve stays open.

The note moves to **Waiting on provider**. A request that holds the claim is emailed at once; the others
wait for the provider's morning email at 09:00 in the practice's time zone, which lists every note waiting
on that provider at your practice, so a provider asked about five notes gets one email, not five. While
anything is open the provider gets one reminder each morning; the deadline is three days.

**Sent to the provider** shows each request as **Waiting for answer**, **Answered**, **Expired** or
**Cancelled**, with what has happened: **Emails** and the time (still waiting for the morning email),
**Emailed**, the reminders sent and the last one, **Not opened yet**, **Opened** or **Opened and verified**
(through the emailed link and its code, or signed in), and **Answer by** with the deadline. **Remind** sends a reminder now, at most once a day
(until then it reads **Remind after** and the time); **Remind and extend 2 days** also moves the deadline,
once per request. **Cancel request** withdraws it, and the provider's next email says so. An **Expired**
request offers **Ask again**, which sends the same questions in a new request. When the provider signs,
their answers are added to the note as an addendum, Bodha reads the note again, your Inbox says the
provider answered and you get an email with a link (no patient details); you also get one when a request
expires. Turn these emails off on your Account page.

### What coders cannot do

- Make compliance decisions or open the **Compliance** page.
- Assign notes to other people, or take a note assigned to someone else.
- Void a note Bodha has read, or restore a voided note (ask an admin).
- Open **Billing**, **Insights** or **Settings**.

## CDI specialist

The app calls this role **CDI specialist** (clinical documentation integrity). You start on **Today**.
Your sidebar holds **Today**, **Inbox**, **Upload notes** and **Review queue**, with **Search** and
**Help**.

- **Send questions** on Today opens the Review queue on **Questions to send**, which is also your
  built-in view.
- Open a note and work its **To fix** tab: leave out what should not go and send the rest as described in
  [Asking the provider](#asking-the-provider). The **CDI** tab shows the **CDI score**.
- You can accept or keep code changes ([Reviewing a note](#reviewing-a-note)), comment, **Flag for
  compliance**, and **Assign to me**.
- Answers arrive in your **Inbox**, and expired requests are reported there too.

What you cannot do: approve a claim (there is no Approve button for you), make compliance decisions,
void, read again, replace the PDF or change the visit type or payor, assign notes to others, or open
**Compliance**, **Billing**, **Insights** or **Settings**.

## Compliance

The app calls this role **Compliance**. You start on the **Compliance** page. Your sidebar holds
**Today**, **Inbox**, **Upload notes**, **Review queue**, **Bulk audit**, **Compliance** and **Insights** (tabs
**Overview**, **Quality**, **Visit levels** and **Access log**), with **Search** and **Help**. Your built-in queue view is
**Flagged**.

### How notes reach you

A note goes to Compliance when someone flags it, when the billed visit is two or more levels higher than
the note supports, or when it carries a high audit risk. The levels are counted from the code as uploaded, so
editing the billed codes does not take the note out of Compliance. When the visit is of the wrong family, such as a
new patient code for an established patient, the levels are those of the medical decision making of each code.

### The Compliance page

1. **Show notes**: **All**, **Billed too high**, **High risk** or **Flagged**. A **Pattern** banner points
   out repeated problems.
2. The first note is shown in full: **Billed**, **Supported**, **In the note**, **Flagged because**,
   **Flagged by** and **Audit risks**. **Open note** opens the full review.
3. Decide:
   - **Confirm** the supported code: the claim is corrected and approved, also when a coder had kept the billed code.
   - **Keep** the billed level: give a reason in **Keep the billed level** and **Keep and approve**.
   - **Ask for addendum** (when the note has questions for the provider): the note opens with the ask
     dialog, as in [Asking the provider](#asking-the-provider). Sending clears the compliance hold and
     the note moves to **Waiting on provider**; when the provider signs, Bodha reads it again and it comes
     back to the queue. The same button is in the claim bar when you review the note. You can **Remind**
     the provider and **Cancel request** for the requests you sent, not for those a coder sent.
4. The next note takes its place; the rest are under **More notes for compliance**.
5. **Flagged providers**, below, is by calendar month: pick the **Month** (this month or one of the 35
   before it). It lists only the providers with a note someone flagged for compliance in that month,
   most flagged first, each with **flagged** in red and their visits, notes billed too high, notes
   billed too low and notes with a high audit risk. Open a provider to see each flagged note: the patient, the day seen, who
   flagged it, the reason they gave (kept even after compliance has acted on the note) and where the note
   is now. A note opens from the list.
6. **Copied text**, below, follows the same **Month**, and shows the practice's window beside it
   (**90-day window**). It lists each provider who used one passage for three or more patients, or for three
   or more visits of one patient, in that month or the window before it, with the number of their notes in
   the month and their **patterns**, and each provider with notes in the month that show signs of an outside
   AI tool (**outside AI notes**). Open a provider to see
   each pattern: its section (**Assessment and plan**, **History of present illness**, **Exam**,
   **Review of systems** or **Time statement**), its notes, patients and first and last day, and below
   the patterns the provider's outside AI notes (patient, day seen and where the note is now; each opens). Open a
   pattern to read the passage and the notes that hold it; a note opens from the list. Opening a passage
   is written to the access log. **Mark as approved template** silences a passage the practice accepts
   (a standard exam, for example): it leaves the list and raises no more audit risks. The approval is in
   the activity log with who and when. A passage that three providers use is treated as the practice's
   template and never listed.

Compliance decisions are signed, like approvals. The person who flagged a note cannot clear it. The
**Same day** panel checks each provider's day for **Time over a plausible day**, **Cloned text** (two
notes of that day share a copied passage that is not an approved template), **High-level share** (a visit
family whose two highest levels are more than 15 points above the CMS share for the provider's specialty,
with five or more visits), **Admission with another visit** and **Two visits for one patient**. These are
for reading; two notes of one patient by one provider on one day are held separately, as **Same visit**, until
someone decides.

### Bulk audit

Admins, coders and compliance use **Bulk audit** to read a provider's past charts, for example two years of notes kept
as one folder per month, or every 99310 of a quarter for a provider whose 99310 share is high, and to review them the
way the practice reviews its regular work: the notes go to the same lanes, level-correct and billed-lower notes are
sampled in rounds, and a coder checks the rest. Bodha never asks, reminds or messages the provider about them, they
never appear on the provider's **My notes** or secure link, they are never billed or exported as claims, and they
stay out of the Review queue, Today, the morning email and Insights' figures.

1. **New project**: give it a **Name**, choose the **Provider**, the **Billed codes** (**Every visit**,
   **99310 only**, or **Other codes** with a list) and the dates of service (**From**, **To**).
2. **Choose folder** (a folder of month folders, such as `2025-01`, `2025-02`), **Choose files**, or **Choose from
   Google Drive** when it is set up (pick Drive folders or notes; a folder's notes are listed under its own folders,
   as with Choose folder, and notes picked one by one as the folder "Google Drive", as described under
   [Uploading notes](#uploading-notes)). Each folder is
   listed with its notes and whether it is **Ready**; files too large to upload or that Bodha cannot read (for
   example password protected), files already uploaded to the project, the same visit as a note of the project,
   billed only outside the project's codes, or dated before 1 Jan 2023 (visit levels then followed the older E/M
   rules) are counted and
   left out. A file with no billed codes goes in and is listed under **To check**, where you can type its code; once
   read, a note whose written visit code is outside the project's codes is set aside, voided by Bodha with the reason
   "billed outside the project's codes", counted under the project's progress bar, and an admin can **Restore** it (it is then kept, even when read
   again).
   A file already in the Review queue can still be read into a project,
   and a file a project holds can still be uploaded to the Review queue. Rows that need a date, a place or a code
   fixed appear under **To check**, followed by the files left out with what you can do about them (**Keep** a
   copy, **Upload anyway** a same visit, correct a date with no code set). A folder of year folders (`2025/12`,
   `2026/12`) keeps each month apart. Every file goes under the project's provider; changing the provider keeps the
   chosen files.
   **Rules** (on the form, or **Rules** on the project page) tells Bodha what to look for in this project's notes.
   **Practice rules** come first: the practice's approved rules from **Settings**, **Setup**, **Rules**, each
   with a checkbox, checked from the start, its billed codes, and how many notes it flags. Uncheck one to leave it
   out of this audit only (it then flags nothing here), and check it again to bring it back; a practice rule is
   changed only in Setup. When a practice rule changes, the project's notes are judged again in the background and the project says **Updating
   rule results** until they are. With no practice rules an admin sees **Add practice rules**. **This audit's
   rules** follow, the project's own:
   Type or **Dictate** what you are looking for ("Look for system wise ROS and physical exam") and press **Turn
   into rules**. Bodha turns it into yes or no questions about each note, phrased so that yes flags the note ("Is
   the review of systems missing or not documented system by system?" and "Is the physical exam missing or not
   documented system by system?"), or into a missing required element. Each question shows the billed codes it is
   limited to when you named them ("Flag 99214 visits where the exam covers fewer than four systems" asks only of
   visits billed 99214), and each rule shows your own words. Anything that needs records outside the note, such as
   claims across visits, is listed with the reason "It needs records outside the note". When Bodha cannot turn some
   of your words into rules it proposes none from those words and says so, so a rule never checks less than you
   asked; say them again more plainly. Sending the same words again within two minutes shows the rules already
   proposed instead of new copies, unless you removed one of them. Dictation says why it stopped (a blocked
   microphone, no speech heard), and words past 2,000 characters are kept in the box with a note to shorten them.
   **Approve** each rule you want, **Edit** its question and billed codes (or its element) or **Remove** it; while
   one of these runs the others are disabled. Bodha answers every approved question as it reads a note, and quotes
   the words its answer rests on. Each approved rule gets a card under **Flags** with how many notes it flags, and
   **Rule** in **Notes** shows those notes. A rule also says how many notes it could not check ("Not checked on 3
   notes"): a question not yet answered on a note, or an element the audit of that kind of note does not look for.
   Combined rules and billed-code rules made before 16 December still show and are checked as before; the earlier
   checks of the review of systems and the exam became questions. A closed project shows its rules but no longer
   changes them. Pressing **Rules** on the form creates the project from it, so the files you chose
   stay, and the address moves to the project's **Upload more**, so leaving or reloading finds that project instead
   of making a second one.
   Notes read before a question was approved or reworded have no answer to it yet. The Rules page then shows
   **Check 1,240 read notes · about $12.40** at the top; nothing is asked until you press it. A question limited to
   billed codes counts only the notes billed with one of them. Bodha asks only those notes, one small question set
   per note, after the notes waiting to be read, shows **Checking 312 of 1,240**
   until it is done, and updates each note's flags as its answers come in. The cost is counted in model spend.
   If more notes came in or the cost went up after the figure was shown, pressing it starts nothing: the button shows
   the new figure, and pressing it again starts the check. Closing the project stops the notes still waiting to be
   checked, and a closed project offers no check.
3. **Create and read** creates the project once and sends the notes (the form locks while it does); the project
   page opens and fills in as Bodha reads them. If Bodha refuses a file while sending (here or in **Upload more**)
   or leaves files out as billed outside the project's codes, **Upload complete** first shows how many notes are
   being read, each refused file with the reason and the files left out; **Open project** then opens the project.
   If the project is closed while you upload, the page says **This project is closed.** and the button to start is
   off.
4. **Review** on the project page opens the project's own review queue: **Ready to confirm**, **Needs a coder**,
   **Compliance**, and the **Level correct** and **Billed lower** samples. Draw a sample, mark each sampled note
   **Bodha is right** or **Not right**, and when the sample passes **Confirm** the round; a billed-lower round
   confirms Bodha's higher level. Open the other notes one by one: the primary button reads **Confirm audit level
   99309** (keep a level with a reason to confirm the billed level instead). Confirming records the audit level, who
   and when; nothing is billed and the provider is never asked. The note then shows **Audited** and leaves the lanes;
   **Reopen** puts it back. With automatic assignment on, project notes are assigned to coders too, counting each
   coder's open notes of the same project.

The project page shows how many notes are read and about how long is left, how many are **Audited**, **Level
correct**, **Billed higher**, **Billed lower**, **Claims to revert** (the Medicare national estimate of the difference
between the billed level and the audited level, else Bodha's, for the notes billed higher, from the 2023 to 2027 fee
schedules, a 2024 note at the rate of its day (the rate rose on 9 March 2024); a note dated before 2023, or a code
Medicare does not price such as a consultation, is counted as not priced) and **Coder agreement**. Once a note is
audited, its audited level decides its outcome. An audited level in another visit family than the billed code (a
99306 confirmed for a billed 99309) is **Billed lower** when Medicare pays it more on the note's day and place, and
**Billed higher** when it pays the same or less; when either price is unknown it is **Billed higher** and not priced.
A note whose visit level Bodha could not read is never **Level correct**: it goes to a coder headed **Visit level not
read**. Notes Bodha could not read are counted under the progress bar; open the row for each reason
and how many notes it holds. A project with such notes and none left to read shows **Not all read**, not
**Report ready**. A note that could not be read still shows its billed level from the uploaded codes. **Flags** opens to the
**Patients seen often** (six or more visits with the provider in one month, each visit a link) and, for a project
of every visit, the provider's **99310 share** by month against the practice's. **Notes** shows the notes by
outcome and billed code, in folders by **Visit month** (the default) or **Visit week** under **Group by**; each folder
says how many notes it holds and how many are billed higher and billed lower, the first one is open, and the filters
apply to every folder. Each folder lists its notes with the **CPT coded**, **Status** and **Audited level** (Bodha's level marked **not yet
audited** until someone confirms one); open a row for each table's required component (Table A, B and C),
**Comments**, **Specific comments** and **Open in note review**. In note review an audit note says **Provider not
contacted** and offers no **Ask for addendum**.

- **Upload more** adds notes to an open project; **Close project** stops it taking more.
- **Import coder levels** reads a CSV of at most 2 MB with a code column and either a file name column or patient
  and date of service columns (a file that is not plain CSV is refused with the reason); the coder's level then shows beside Bodha's and **Coder agreement** counts them. Only the
  matched codes are kept.
- **Download report** saves a CSV in the coders' workbook format: a summary (notes read, audited, failed and why,
  level correct and its percent, billed higher and lower, claims to revert from the audited levels, coder agreement),
  then one row per note: Date of service, Patient, Table A, Table B, Table C (Required component present, Required
  component absent, Not required), CPT coded, Status, Audited level, Bodha level, Coder level, Difference (USD),
  Comments, Specific comments (each item with Yes or Not mentioned) and the note's id. The download is in the access
  log.

**Insights**, **Visit levels** shows the same flags for the practice's regular work by **Quarter** or **Month**:
each provider's 99310 share of subsequent nursing facility visits against the practice's (**Above practice**,
**In range**, **Few visits** under ten, or **No practice baseline** when the practice has fewer than ten), each opening to its months, and the patients seen six or more times
by one provider in a month.

### More of your work

- In the Review queue you can accept or keep changes, approve ordinary notes and flag notes, as in
  [Reviewing a note](#reviewing-a-note). On a note you can also download the **Audit package** and
  **Show removed** comments.
- **Insights**, **Quality** has **Blind audits**, **Evaluation** and **Autonomy**. **Start audit** opens
  **Start a blind audit**: choose the scope (practice, provider or specialty), the dates, the number of
  notes and the reviewers. Reviewers code each note without seeing Bodha's answer, and the results show
  **Agreement with the auditor** for the visit level, diagnoses and modifiers. Below the audits,
  **Sampled rounds** shows for **Level correct** and **Billed lower** the **Rounds drawn**, **Samples
  checked**, **Right**, **Not right** and the **Agreement** with its 95% interval, for the dates you pick
  (**From** and **To**; the last 90 days at first). You can read evaluation
  runs and each provider's auto-approval eligibility; running an evaluation and switching auto-approval
  are for admins.
- **Insights**, **Access log** lists who opened, changed or exported each note, and which lists and searches showed it, who opened files to split, and who changed facilities
  or specialty lists. Filter by person, dates,
  action, note, patient name or date of birth, and **Export** the result. The patient name and date of birth
  stay on the page only: they are not part of the page's address, so a copied link or the browser's history
  never holds them.
- **Insights**, **Overview** is described under [Viewer](#viewer).

What you cannot do: ask the provider, assign notes, void, read again, replace the PDF or change the
visit type, open **Billing** or **Settings**, or see **Usage**.

## Biller

The app calls this role **Biller**. You start on **Billing**. Your sidebar holds **Today**, **Inbox**,
**Upload notes** and **Billing** (tabs **Ready to bill** and **Remittances**), with **Search** and
**Help**. **Review queue** is not in your sidebar, but Today's lists, **Up next** and Search still open
notes for you to read.

### Ready to bill

- **Billing summary**: **Visits**, **Ready to bill** and **Exported today** (click either to list those
  visits), **Held for provider**, **Changed in review**, **As billed**.
- **Show visits**: **Not exported**, **Exported**, **Exported today** or **All**. The **Approved visits**
  table shows each patient, provider, **Final codes**, the estimate, whether the codes changed in review,
  who approved, and a **Defense packet**.
- **Export N claim lines** (choose the **Format**, CSV or JSON) downloads the visits not yet exported, up
  to the number on the button, and marks them exported. In **Exported**, **Export files** lists earlier
  files to download again.

### Sending to the clearinghouse

When an admin has connected a clearinghouse, a **Claim** column shows each visit as **Missing
information**, **Ready**, **Sending**, **Sent**, **Accepted**, **Rejected** or **Not delivered**.

1. **Details** opens **Claim details**: the payor, patient name, birth date, sex and address, the
   relationship to the subscriber, member ID and group number. **Visit** holds the **Service facility**
   for a visit away from the office, the **Admission date** for an inpatient, the referring provider and
   the **CLIA number** for a laboratory code. **Drugs** holds the NDC, quantity and unit of each drug
   code, once for each set of modifiers it is billed with, such as **J3301** and **J3301-JW**. A claim
   cannot go out while it lacks the facility or its nine-digit ZIP code, the admission date, the CLIA number of a
   test billed with modifier QW, or the NDC of a drug billed to Medicaid. **Save**.
2. **Send N claims** delivers the 837P claim file (the standard electronic claim) for every visit marked
   **Ready** when claims go by SFTP. **Download 837P** saves the same file for practices that upload to
   their clearinghouse's portal.
3. **Claim files** lists each file sent, with its acknowledgements (**accepted** and **rejected** counts,
   **File accepted**, **File rejected** or **File pending**). With SFTP Bodha collects responses about
   every ten minutes; **Upload response** adds a clearinghouse response file yourself.
4. A rejected claim comes back to **Ready to bill** with the reason, and your Inbox says **A claim was
   rejected**. Fix the claim details yourself with **Details**, or ask a coder, compliance reviewer or
   admin to reopen the note when its codes need correcting, then send it again.

### Remittances

**Upload 835** reads the payor's electronic remittance file. **Files** lists each one; choose a file to
see its lines and **Show lines**: **All**, **Downcoded**, **Denied** or **Unmatched**. **Draft appeal**
writes an **Appeal letter** to **Copy** or **Download**, with the **Defense packet**, before the **Appeal
by** date. A line the payor reverses in a later file loses its **Appeal by** date and has no appeal; the
reversal itself shows as Other.

What you cannot do: decide findings, approve, reopen, flag or ask the provider (you can read notes and
comment), assign notes, set the appeal windows, set up the clearinghouse or charges, or open
**Insights** or **Settings**.

## Viewer

The app calls this role **Viewer**. You start on **Today**. Your sidebar holds **Today**, **Upload
notes** and **Insights**, with **Help**.

- **Today** shows how many notes wait in each list and the uploads **Being read**: the six uploaded most
  recently in the last three days, whatever their date of service, and the rest summed as **N more
  uploads**. The figures are not links for you.
- **Upload notes** works for you as for everyone ([Uploading notes](#uploading-notes)).
- **Insights** shows the practice's figures for a **Period** (**7 days**, **14 days**, **30 days** or
  **Quarter**): **Notes read**, **Billed on time**, **Matched the note** and the **Est. Medicare national
  difference**, then **Notes read per day**, **Billed codes vs. the note**, **Estimated Medicare national
  difference**, **Coder productivity**, **Visit levels vs. CMS** and **Provider queries**. **Providers**
  is by calendar month: pick the **Month** (this month or one of the 35 before it; type a year in the menu to narrow it) and each provider
  shows their visits with a date of service in that month as **Notes**, **Matched**, **Billed too high**,
  **Billed too low**, **Sent to provider** (questions sent, not cancelled), **Flagged** (for compliance),
  **High risk** (a critical audit risk in the current reading), **Straight to billing** (approved as
  billed, never asked or flagged) and **Copied text** (visits that hold a passage listed under Copied
  text on the Compliance page). Four columns after **Billed too low** count how often the provider went
  against Bodha's level when asked: **Accepted the lower level**, **Added an addendum** (to support the
  billed level instead), **Approved the higher level** and **Kept the billed level** (a billed level lower
  than the note supports). On a phone the table scrolls sideways with the provider's name kept in view.
  These figures are not links.

What you cannot do: open notes or the Review queue (the provider names in **Recent uploads** link there,
and the page answers **Your role can't open this page.**), search, use the Inbox, comment, or open
**Billing** or **Settings**.

## Organization admin

An organization groups practices. Bodha HQ makes someone an organization admin by email. Someone new
to Bodha gets an email to set a password. Someone who already has a role in a practice gets an email
saying they are now an admin, and opens the organization from the account menu (your name at the bottom
of the sidebar), where it is listed as the organization's name followed by **Organization**. An organization
admin always signs in with two-step verification, whatever their role in a practice; one who has not set it
up is asked to at the next sign-in.

An organization admin with no role in any practice, or whose practices are all closed, still signs in.
They go straight to the organization, which the sidebar lists under **Organizations**. Two-step
verification is always required for this kind of sign-in, so the first sign-in sets it up. The account
menu offers **Account** (signed-in devices, recovery codes and appearance) and **Sign out**. To work in a
practice, use **Get access** or **Open** on **Practices**.

The organization has five tabs.

- **Practices**: each practice with its plan, **Combined billing**, users and active providers.
  - Turn **Combined billing** on to bill a practice through the organization's plan. Turned off while the
    organization pays by subscription, the practice keeps the organization's plan to the end of the current
    period and the organization is charged for the charts it reads until then; after that the practice pays
    on its own.
  - **New practice** adds a practice (name, time zone, and agreement to the terms).
  - **Add person** invites someone with a role in one or more of the practices. Someone new joins the
    first of them by choosing a password and accepts the others on their Account page; someone with an
    account accepts each on their Account page.
  - **Open** switches you into a practice where you have a role. **Get access** gives you a role in a
    practice where you have none: choose the role, give a reason, and the practice's admins are told by
    email.
- **Insights**: a **Period**, totals for **All practices** (**Notes read**, **Approved**, **On time**,
  **Estimated difference**) and a row for **Each practice**.
- **Plan**: **Plan and billing** for the **Combined plan**, with the **Practices in combined billing**.
  Choosing, paying, managing and cancelling work as on a practice's Plan tab.
- **Domains**: the organization's **Email domains**, claimed for a chosen practice and verified the same
  way as on a practice's Team tab.
- **Single sign-on**: the same settings as on a practice's Security tab, covering the organization's
  practices.

When the organization's plan ends and you sign in through a practice, only the organization's **Plan**
opens, and the account menu offers only the organization and **Sign out**, until the plan is renewed.

What you cannot do: open a practice's notes without a role there (use **Get access**, which is
recorded), add or remove organization admins, or take a practice out of the organization. Bodha HQ does
those.

## Bodha HQ

Bodha HQ staff sign in at admin.bodhaai.co. The app shows the role as **Platform admin**. There is one HQ
role: every HQ account can do everything below. Two-step verification is always asked, and HQ is signed
out after 7 days without use. HQ accounts cannot open practice screens or patient notes.

The sidebar holds **Overview**, **Practices**, **Organizations**, **Spend**, **Usage**, **Activity log**,
**Demo requests**, **Team** and **Security**. **Search** finds an organization, practice or email.

- **Overview**: the **Platform** figures. **Organizations** opens the organizations list,
  **Practices** opens the live practices, and **Model cost this month** and **Costly notes this month** open
  Spend for the month; the
  others (people, notes read and waiting, failed reads, model tokens and cost in 24 hours) are not links.
  **Needs attention** and **Most waiting** list practices to look at.
- **Practices**: **Add practice** (name, first admin, plan, seats, renewal date, time zone). **Show**
  filters by **All**, **Live**, **Active**, **Trial**, **Ending soon**, **Ended**, **Blocked** or
  **Closed**. **More** for a practice: **Edit**, **Resend admin invite**, **Send admin password reset**,
  **Add admin** (with a reason), **Renew** (plan and length), **Block** or **Unblock**, **Close practice**
  (records kept) and **Purge records** (type the practice's name to confirm). **Places of service** keeps
  the list every practice chooses from: office and outpatient (11, 19, 22), home and residence (12, 13, 14, 33,
  55), nursing facility (31, 32, 54, 56), hospital (21), emergency (23) and telehealth (02, 10). A practice's own page has **People**, **Plan & renewal**,
  **Spend**, **Activity** and **Places**. **Plan & renewal** shows the plan (**Complete**, **Enterprise** or
  **Coding**), the rate per chart, the charts read this month and the amount, with **Change tier**:
  **Complete** at the listed rate, **Enterprise** with its **Rate per chart in cents**, or, for a practice
  already on it, **Coding** (rate empty for $0.20). Coding cannot be given to a practice that has left it,
  and moving a practice up leaves its features as they were.
  **Checks** below it switches each of the practice's checks on or off for them, the same list the
  practice's admin sees in Setup; a check outside the tier shows locked with the tier that includes it.
  Each change is in **Activity** with what was switched.
- **Organizations**: **Add organization**. An organization's page has **Practices** (**Add practice**,
  bill a practice with the organization, **Remove from organization**), **Admins** (**Add admin** with a
  name, an email and a reason, **Remove**; someone without an account gets an invite to set a password
  and shows as **Invited**, with **Resend invite**, until they do), **Plan & renewal** and **Spend**, with **Renew**, **Edit**, **Close
  organization** and **Purge records**.
- **Spend**: model cost by practice and provider for a range (**This month**, **Last month**, **Last 30
  days**, **This year**, or your own dates), with **Download CSV**. **Costly notes** below lists the notes read
  in the range whose readings together cost more than 20 cents, costliest first, with the practice, provider,
  the note's id, readings, tokens, cost and last read; a practice's and an organization's **Spend** tab show
  their own. Under **Model cost**, Bodha names what reading uploaded files, drafting rules and evaluation
  cases cost on top. Bodha also emails the alerts address when a note passes 20 cents. Nothing is stopped or
  capped.
- **Usage**: time per task and stalls across practices for a period.
- **Activity log** (the page is headed **Activity**): every HQ action, filtered by search, action and
  practice. The search looks through the whole log (who, the action, the detail and the practice's name)
  once you pause typing, and starts again from the first page; **Export** saves every entry that matches,
  not only the page on screen. **Verify audit log** checks that no entry was changed or removed.
- **Demo requests**: requests sent from the website.
- **Team**: **Invite** another HQ account; **More** offers **Resend invite**, **Deactivate** and
  **Reactivate**.
- **Security**: your signed-in devices, recovery codes and **Appearance**.

The account menu has **Take the tour** and **Sign out**. HQ has no Help page.

## Provider signed in

A provider the practice invited from **Settings**, **Setup**, **Providers** sets a password from the email
(or, with an account already, accepts under **Invitations** on the Account page), sets up two-step (the practice asks for it unless it turned it off) and signs in at www.bodhaai.co. The
sidebar holds **My notes** and **Inbox**; the account menu holds **Account**, **Appearance** and **Sign out**.
Nothing else of the practice opens: no queue, upload, billing, insights or settings, no other provider's
notes, and no money, audit risk or reviewers' notes.

- **My notes** has three parts. **Needs you** lists every open question and visit level request for you at
  this practice, each with the visit date, the patient, what is asked (**2 questions** or **Visit level**) and
  **Answer by** with the deadline. **Waiting** lists the notes you signed an addendum for while Bodha reads
  them again. **Done this month** counts your notes this month whose visit level was correct.
- Open a note to answer it exactly as on the secure link below. **Your note** is on the left as the original
  PDF, with the parts the questions and the visit level rows quote highlighted; **Text** shows the note as
  text instead, and your device remembers the choice. On the right, **What to fix** comes first, in the order
  the practice's coder reads it (what is missing from the note, medical necessity, diagnosis detail, the
  note's findings, then the practice's other questions), then the questions in that same order (under
  **Questions · 2 to answer**, open when you arrive), the addendum preview, your
  signature and **Sign and add to note**. Diagnosis details and points to review sit under one request each,
  the request said once with each diagnosis or point listed under it, and medical necessity says what is weak
  in the note under its request. On a phone the note comes first. A visit level request also lists, for **Problems**,
  **Data**, **Risk** and **Time**, what the billed level needs, what the note shows, **Met** or **Short**, and
  the quotes.
- Instead of the link email you get a short one: "3 visit notes need you at Sunrise SNF" with the deadline,
  one line per visit day saying what is missing ("Visit 1 · 3 things missing: Visit level · Medical
  necessity · Diagnosis detail"; an item sent from **To fix** is named by its section: **Missing from the
  note**, **Medical necessity**, **Diagnosis detail** or **Points to review**) and **Sign in to Bodha Assure**. It carries no link to the requests and no
  code. The **Inbox** shows "3 notes need you".

## Provider answering through the secure link

Providers who were not invited to sign in answer through a link. When a coder, CDI specialist, compliance or an admin asks a question, the
provider gets an email from "{Practice} via Bodha Assure", replying to the person who asked. It greets them
by name, says who asked, how many notes and questions and about how long they take, the deadline, that the
answers become a signed addendum in their own words, how to reach the practice and why they received it.
Before the button, one line per visit day says what is missing by kind and how many ("Visit 1 · 3
things missing: Visit level · Medical necessity · Diagnosis detail"). It never names a patient, the date of a
visit, a diagnosis, a code, the questions or anything clinical. One email a day covers every note waiting on
them at that practice (a request that holds the claim is sent at once), and a withdrawn request is mentioned
in the next one. Texts carry the practice, the count, the deadline, the link and "Reply STOP to opt out", and
are sent only when the practice can send texts.

```mermaid
flowchart LR
    A["Ask provider in Bodha Assure"] -->|"email or text with a secure link"| B["Provider opens the link"]
    B -->|"six-digit code"| C["Provider answers and signs"]
    C -->|"signed addendum"| D["Added to the note"]
    D -->|"Bodha reads the note again"| E["Back in the Review queue"]
```

1. Open the link. The page names the practice and how many visit notes need your answers, and asks you to
   **Verify it's you**: **Send code**, then type the **Six-digit code** sent to your email or phone.
   **Remember this device for 30 days** (not ticked; tick it only on a device that is yours) lets this device skip the code next time; **Forget this
   device**, at the foot of the page, undoes it. Then **Verify**. **Send a new code** if it does not arrive.
2. Every note waiting on you at that practice is listed, each headed **Visit** and its date, then **What to
   fix**: each thing the practice asks you to look at, in the words it sent, with its kind under it (**Visit
   level**, **Medical necessity**, **Diagnosis detail** or **Question**); for a visit level, in plain words
   what the note does not yet show. Diagnosis details and points to review are asked once, with each diagnosis
   or point listed under the request, and medical necessity says under its request what is weak in the note.
   The questions below follow the same layout, one numbered answer for each diagnosis or point. It never names a code or money. Open **Your note** (or **Open PDF** for
   the original) and open **Questions** to read them; each quotes the part of the note it is about, and some
   say which section of the note the answer belongs in.
3. Answer each question, with an optional **Comment**. Choosing **Other** asks for **Your answer**. A question
   in the practice's own words can be marked **Doesn't apply**, with a **Reason** if you like; it needs no
   answer and adds nothing to the addendum. If nothing applies, you still sign, and nothing is added to the
   note. Answers are saved as you go (**Saved**), so a dropped connection or an expired session loses
   nothing.
4. Each note shows its **Addendum preview**: "Late entry by" you, the day you sign and the visit, then one
   statement per question in your words. **Edit wording** lets you rewrite it; **Use my answers** goes
   back to the statements built from your answers.
5. Sign once for all of them: **Use my saved signature** or **Use a new signature** (tick **Remember my
   signature for this practice** if you like), tick **This is clinically accurate** and **Sign N addenda**
   (or **Sign and add to note** for one). Each note still gets its own signed, sealed addendum.

A **Visit level change** request shows the levels as a small ladder (the supported level filled, the billed
level as a ring), the billed and approved levels and the evidence. When the approved level is lower, choose
**Accept 99214** or **Add an addendum**: the addendum opens the questions about what the note is missing
(shown as requested by Bodha), to answer and sign as usual, and Bodha reads the note again. The coder who
asked about the level is still told when you answer. After one addendum only **Accept** is offered, and a
99310 the note supports as 99309 offers only **Accept 99309**: a stable patient's visit cannot become a
99310 by an addendum, so such a request lists nothing under **What to fix** and Bodha never asks you
what would support 99310. When the approved level is higher, choose **Approve 99215** or **Keep 99214**. A comment
is optional. Then **Send**. Until you answer, the claim waits; after three days a lower level is billed as
approved and a higher one goes back to the coder.

A reminder never replaces the earlier link: every link keeps working until its requests close, while you are an active provider of a practice that is open. A closed link
says so at once, without a code: **Answered on**, **Cancelled by the practice on** or **Expired on** and the
day. After answering, the same link (after the code, or straight away on a remembered device) shows what
you signed under **Signed**. A session lasts two hours and is renewed while you work; if the page says
**Verification expired. Your answers are saved.**, verify again and you return to the same answers. The
provider sees only their own requests at that practice and cannot change codes.

## Shared by everyone

### Uploading notes

Every staff role can upload. Open **Upload notes**, or drag notes onto any page (**Drop notes to
upload**) to be taken there with the files.

1. Drop the files on **Drop visit notes here** or use **Choose files**. Only PDF and Word (`.docx`)
   files are added; Bodha turns a Word note into a PDF and keeps the original, which note review offers
   as **Original Word file**. An older `.doc`, a
   password-protected or a macro-enabled file is refused: save it as `.docx` or PDF.
   When your practice has Google Drive set up, **Connect Google Drive** sits beside **Choose files**. Press it once:
   sign in to Google in the window that opens and allow Bodha to open the files you pick. Bodha remembers the
   connection for you in this practice and shows **Connected as** your Google email, with **Disconnect** to end it.
   From then on the button reads **Choose from Google Drive** and opens your Drive directly. Under **My Drive**,
   **Shared with me** or **Shared drives**, select notes or whole folders (several at once) and choose **Select**.
   Only PDF, Word and Google Docs files and folders can be selected; the rest are greyed out. A picked folder is read
   with every folder inside it ("Listing 1,240 files…"), and each picked folder shows how many files it held, with
   **Open folder** to go back into it. When Google will not list a folder, cannot list all of it, or lists nothing, it reads **Open the
   folder and select its files**: press **Open folder** and select the notes inside it. Bodha fetches the notes in
   your browser ("Fetching 12 of 48 from Google Drive"), brings a Google Docs file in as a Word file, and adds them
   as if you had chosen them; files over the upload limit are skipped with the reason, a Google Docs file over
   Google's 10 MB export limit is named, and a file Google would not give is named. A long pick does not stop after
   an hour. **Google Drive is busy, try again** means Google asked Bodha to slow down: wait a minute and pick those
   files again. **Connect Google Drive again.** means Google ended the connection (you removed Bodha's access in
   your Google account, or did not use it for six months): connect again. **That Google account is already connected
   by another person.** means a colleague connected the same Google account to Bodha: connect your own Google
   account. Cancelling changes nothing; if the Google
   window does not appear, allow pop-ups for this site and press the button again.
2. Bodha reads each file and fills in what it finds (**Read from note**): patient, provider,
   date of service, place and payor. Gemini reads every page and the file name, and gives the exact words
   behind each value. Bodha keeps a value only after checking it:
   - the provider must be one of yours;
   - the date must be a real date and not in the future;
   - the place and payor must be in your lists;
   - a code must be a CMS code for the date of service, such as a visit, lab, drug or vaccine code.

   A value whose words are not found in the file is marked **Check**, and so is a date of service when the file
   name starts with a different date than the pages, a date whose words do not show its year and day, a code
   whose words do not show the code, and a provider whose NPI on the note is not the one in your list. Bodha
   never takes a bare date such as a lab or vital-sign date as the date of service. A scanned file's pages (the
   first five and the last) are read first, which takes a few seconds. If the reading fails or takes too long, the
   row is left for you to fill in; the screen answers within a minute whatever happens, and the next time the file
   is added it is read again.

   A file named like `2026-11-25 - REYES MARISOL - 99215.pdf` fills the patient and billed code. A name such as
   `Office Visit`, or the provider's own name, is not taken as the patient. A visit code the note states (such as
   `CPT coded - 99214`) shows in **Billed codes** with **Read from note** under it. Leave it and Bodha takes it
   from the note, or type over it. Dropping the same files again does not read them again. The rest fills itself where it can: a practice with one provider gives
   every file that provider and its usual payor; a file the note says nothing about takes the provider,
   date or place that more than half the files read or were given and none contradicts (marked **Check**),
   else the provider's usual place (marked **Check** when most files read another place); and the visit
   type is left at **Automatic**: Bodha sets it from the billed visit code when the note is stored (99304
   to 99306 an initial visit, 99307 to 99310 a subsequent visit, 99202 to 99205 a new patient, 99211 to 99215
   established), and keeps a visit type you choose for the row. The note's **History** says which. A visit type
   taken from the billed code is checked against the note when it is read: a note that shows a follow-up visit
   billed as initial gets a different-family suggestion. The place is never assumed before the file is read,
   and choosing a provider never replaces a place the note gave or you chose.
3. **All files** sets the **Provider for all**, **Date of service for all**, **Place of service for all**,
   **Payor for all** (recommended, never required) and **Visit type** in one go. A date of service, here or on a
   row, cannot be after your practice's today: the calendar stops there, a later date typed in is marked, and
   Bodha refuses an upload that names one.
4. Check each row's **Status**: **Ready**, **Check** (Bodha filled or was not sure of a value; look and
   **Confirm**, or change the value), **Fix code** (a billed code is not valid), **Duplicate** (the same
   file twice; **Keep** to upload it anyway), **Already uploaded** (left out), **Same visit** (a note of the
   same patient, provider and date of service is already in Bodha, for example a re-scan or a second export of
   the visit; the row names that note and links to it if you can open notes, and the file is left out unless you
   press **Upload anyway**, for two real visits on one day; the provider and date stay on the row to correct a
   wrong guess, and moving the row to another provider or date asks again; for a corrected note, open that note
   and use **Replace PDF** instead), **Left out** (Bodha cannot
   take the file, and the row says why, for example "Too large: 52 MB, limit 40 MB" or "locked.pdf is password
   protected; save it without a password"), **No code set** (the date of service read from the file is one Bodha
   cannot read: before 1 Jan 2023, when visit levels followed the older E/M rules, or with no ICD-10-CM code set;
   the row says so and the file is left out unless you correct a misread date) or **Optional** (no billed codes). Changing one value clears **Check** for that value only.
   **Confirm all N** confirms every row
   to check at once. Each row shows the payor under the place and the visit type under the billed codes.
   **Add files** below the table adds more.
   **Several notes**: one file holds more than one visit. Press **Split**. Bodha shows the pages in the notes
   it found, with the patient and date of each; check them against the pages, because one note must never hold another
   patient's page. Between two pages, start a new note; from a page's menu, move it to another note, make it its own
   note or leave it out (a fax cover, for example). Lab results stay with the note before them. **Split into N notes**
   puts the notes in the table as rows of their own, and **Keep as one note** leaves the file whole. Files that came by
   email, the watched folder or the EHR wait under **Files to Split** on this page. Each note is one chart, a second
   split of the same file is charged only for notes beyond the first count, and note review offers **Original file**
   with the note's pages.
5. **Start reading N notes**. While it is not ready the bar says how many files need a provider, date and
   place, how many are to check and how many have a code to fix, and **Show** goes to the field that holds
   back the first such file, on whichever page it is. The page then shows **Upload complete**, where the
   keyboard focus lands, and confirms how many are being read; **Open in the review queue** (one batch) or
   **Go to Today**, or **Upload more**. When every file was already uploaded, only **Upload more** is offered.
   The files left out are listed with their reasons ("big.pdf · Too large: 52 MB, limit 40 MB").
   A file Bodha found to be the same visit only while uploading (for example two files of one visit in the same
   drop) is named under **Same visit, left out**; add it again and press **Upload anyway** if it is a separate
   visit. Notes that arrive by email, the watched folder or the EHR are never left out this way; once read they
   wait for the decision below.

#### Thousands of notes at once

You can add a provider's whole history in one go; 5,000 notes is the size Bodha is built for.

- Files are read 20 at a time, and the rows fill in as it goes; the count above the table says how
  many files are still **Reading**. For 1,000 notes expect a few minutes, for 5,000 about a quarter of an
  hour, depending on your connection. **Start reading** waits until every file is read. A file Bodha cannot
  take shows **Left out** with the reason and is not sent; a file that could not be read stays in
  the table for you to fill in. Leaving the page, **Upload more** or removing a row stops the reading
  of those files, and leaving the page stops a Google Drive import's downloads.
- The table shows 50 files a page; **Previous** and **Next** above it move between pages, and **Show** opens
  the page with the next file to fix.
- **Start reading** sends the notes 25 at a time, oldest date of service first, and the page shows **Sending
  notes** with how many are sent. Keep the page open until it finishes: your browser asks before you close
  or reload it, and a link to another page, **Back**, a note opened from search or the tour asks **Stop sending
  notes and leave this page?** first. Leaving
  stops the sending; the notes already sent are being read. All the notes of one provider, date and place
  stay one batch. Reading files and sending count as using Bodha, so you are not signed out for
  inactivity while they run.
- If the connection drops, Bodha tries again by itself. If a file is refused (for example "scan.pdf is
  not a readable PDF") or the connection stays down, sending stops: the notes already sent are being read and
  leave the table, the bar shows the reason, and **Start reading** sends the rest once you remove or fix the
  file, counting on from the notes already sent. A note is never read twice: one sent again after a lost
  connection counts as sent, and one uploaded before shows as already uploaded.
- Each file can be up to 40 MB; a larger one is left out as soon as you add it ("Too large: 52 MB, limit
  40 MB") and never sent. More than five files already uploaded, left out, or skipped because they are not
  PDF or Word, are counted rather than named.
- A note too long for the model to read in one go (more than 1,000 pages, or more text than it takes) is not
  read: it shows "This note could not be read. Too long to read: 1,240 pages, limit 1,000". Upload the visit's
  own pages instead of the whole chart.
- The model reads about 960 notes an hour, oldest visit first, while other practices' notes keep moving:
  1,000 notes take about an hour and 5,000 about five hours. **Today** shows the six latest uploads and
  sums the rest in one row, **N more uploads**, with **All uploads** to see them here.

**Recent uploads** lists every batch with who uploaded it, how many notes it holds and whether they have
been read, including batches from email, the watched folder and the EHR connection. An admin can void a batch
from its **···** menu (see [Work only admins can do](#work-only-admins-can-do)); a batch whose notes are all
voided leaves the list. If no provider has
been added yet the page says **Add a provider in Practice setup first.**, and an admin sees **Open
Practice setup**.

### Sampled approval

Every note is coloured by its visit level: **Level correct** (green), **Billed lower** (orange: the note
supports more than was billed) and **Billed higher** (red). Notes that need nothing else can be approved in a
round instead of one by one.

1. In the queue, pick **Visit level** **Level correct** (or **Billed lower**). The panel says how many notes
   wait and what share is sampled. **Draw a sample** puts every waiting note of that colour in a round and
   picks the sample: the admin's share, at least 5 notes, spread across visit codes, plus one note of each
   top visit level, one of each provider new to Bodha, and the notes where Bodha's own reading is least sure
   (its answers on the level differed, a quote it gave was not in the note, or the level rests on just two of
   the three decision-making elements), at most a fifth of the sample and never more than 5. Sampled notes are
   assigned to the coders. With
   sampling on, Bodha also draws a round of each colour by itself at 7 in the morning when no round is open
   and at least 5 notes wait.
2. Open each sampled note and mark **Bodha is right** or **Not right** in its **Sample check** bar (or in the
   panel). Approving a sampled note on its own counts as **Bodha is right** when you kept every choice Bodha
   made (accepting a higher level Bodha found counts too). A note marked not right, or whose choices you
   changed, leaves the round to be reviewed on its own; a note that moves for another reason (read again,
   flagged, sent to the provider) leaves without a check and another note of the round is sampled instead. If you
   change a choice on a note you marked right, it counts as not right.
3. When the share marked right reaches the **Pass mark**, the panel offers **Approve N notes** (**Approve next
   200 of N** for a larger round), which approves the notes with your signature. Notes that can no longer be
   approved together, whose coder chose **Keep** when the round bills the higher level, or whose provider cannot
   be reached when the higher level needs the provider, leave the
   round and are reviewed one by one; the panel says how many. Below the pass mark Bodha samples the same
   number again once; still below, the round ends, the panel says **The sample missed; these notes go back for
   one-by-one review**, and those notes stay out of **Approve all** and later rounds until Bodha reads them
   again. **Approve all** in the queue also leaves out notes that are in a round.

How often the checked samples were right, per colour and over any dates, is on **Insights**, **Quality**,
under **Sampled rounds** (admins and compliance).

Billed-higher notes, and notes with a **Copied text**, **Repeat visits** or **Outside AI tool** risk, are never sampled. Approving one at the lower level asks the provider to accept it or add
an addendum (unless an admin turned that off), and the claim bar says so before you approve; a provider with
no email or phone on file is not asked and the claim goes on. A billed-lower note bills as billed unless you
accept the higher level; with **Ask the provider to approve a higher visit level** on, that asks the provider
first (a provider with no email or phone on file must be given one, or the billed level kept), and a round of
billed-lower notes is approved at the higher level and asked of each provider in one message. When the
provider keeps the billed level, the note comes back with the billed level chosen, and with the visit code as
uploaded if a coder had edited it. Accepting a visit code of another family that pays more needs a reason. The level is compared with
the codes as uploaded, so editing the billed codes up to the level Bodha found still asks the provider, and an
edited note is never sampled.

### Inbox

For everyone who can open notes: answers from providers, mentions, notes compliance returned before it
asked for addenda instead,
assigned training, join requests, rejected claims and plan notices. **Mark all read** clears the count
in the sidebar.

### Search, Assigned to you and keyboard shortcuts

- **Search** (or Ctrl+K, or /) finds any note by patient, provider, file name or code, including approved
  and exported ones. It is there for everyone who can open notes; bulk audit notes are found only by admins, coders
  and compliance, and a note's project is named without a link for anyone who cannot open the project. Typing a word such as appearance, theme,
  dark or text size also offers **Appearance** above the notes. **Help** has an **Appearance** section too.
- **Assigned to you**, on Today and on the **Training** page, lists blind audits and training sets you are
  asked to code. **Code** opens the next note; training then shows **How you compared** with the final
  claim and Bodha.
- Press **?** on any screen to see its shortcuts. In a note, J and K move between the findings of the tab
  you are on, Y accepts a change (includes, on **To fix**), N keeps the billed code (leaves out), E opens the
  billed codes on **CDI** to edit them, Shift+Y accepts all supported codes, 1 to 4 open the tabs, A approves (for
  compliance, confirms) and Q asks the provider.

### Your Account page

Choose your name at the bottom of the sidebar, then **Account**, or **Appearance** to go straight to the
theme. It holds:

- **Invitations**, first when a practice has invited you: each practice with the role it offers, **Accept**
  (you switch into it, after your two-step code if it asks for one) or **Decline**.
- **Practices**: the practices you belong to, **Leave** one, or **New practice**.
- **Signature** (for admins, coders, CDI specialists and compliance): **Add signature** by drawing,
  typing or uploading a photo, then **Adopt signature**. Approvals and compliance decisions are signed
  with it.
- **Signed-in devices**: **Sign out** one device or **Sign out everywhere else**. After single sign-on the
  list holds only the devices in the practices it opens.
- **Recovery codes**: how many are left, and **New codes** with a current six-digit code.
- **Appearance**, first on the page; see below.
- **Email**: **Email me a daily summary** and **Email me when a provider answers or a request expires**
  (both on to begin with), for everyone who can open notes. Admins and compliance still get the 07:00
  email on days something needs their help (**Needs your help**): notes waiting on providers more than 2
  days (linking to that list) and provider requests that expired, notes due with no one assigned, samples
  to check in each colour, notes Bodha could not read, compliance cases past due, new copied-text patterns and notes with signs of an outside AI tool in the last day, refused emailed notes,
  failed EHR pulls, invites that expired before the person joined (resend them from Team), and payment,
  plan, claim or join notices. An admin's daily summary also gives **Level correct in the last 7 days**
  with its count, when Bodha read a visit level in them.

### Appearance

**Appearance** sets **Theme** (**System**, **Light**, **Dark**), **Text size** (**Default**, **Large**,
**Larger**) and **Reduce motion** (**System**, **On**, **Off**). System follows your computer's own
setting. Changes apply at once, are saved to your account so they follow you to other computers, and the
device remembers them for the sign-in page. HQ finds Appearance on its **Security** page.

### Signing in

- Enter your **Email** and **Password**, then **Continue**. **Forgot password?** sends a reset link.
- **Continue with Google**, **Microsoft** or **Yahoo** appear when they are turned on. Use the same email
  your account has.
- If your email's domain uses single sign-on, **Continue with single sign-on** appears. When single
  sign-on is required the password field is hidden; break-glass admins choose **Use a password**.
- **Two-step verification**: enter the six-digit code from your authenticator app. The first time,
  **Set up two-step verification** shows a QR code to scan with Google Authenticator or Microsoft
  Authenticator (open that row for the steps) (the same code until you sign in again, and
  you have 15 minutes), then **Save your recovery codes**. Your other devices are signed out and you get
  an email about it. If you lose
  your phone, **Use a recovery code**, then **Set up a new phone**; if you lose both, ask an admin to **Reset two-step**.
- A new team member opens the invite email, chooses a password (**Set password**) and is signed in to the
  practice that sent that email. Invitations from other practices wait on the Account page. Someone who
  signs in with Google, Microsoft or Yahoo before choosing a password joins nothing yet: the Account page
  shows their invitations to accept. Single sign-on accepts the invitation of the practice that claimed
  the email's domain. A new practice starts from **Start a free trial**.

If sign-in says **Your practice's plan has ended.**, ask your admin to choose a plan. If it says **Your
practice has no free seat. Ask an admin.**, an admin needs to free or add a seat.

### Staying signed in

Bodha Assure keeps you signed in on a device until you have not used it for 7 days, unless your admin
chose a shorter time (15 minutes up to 7 days). After 30 days you sign in again even if you used it every
day. Sending notes and reading them before they are sent count as using it, and using any tab keeps every tab
signed in. When you are signed out for not using it, every tab goes to the sign-in page, which says **Signed out
after inactivity**. Signing out in one tab signs out every tab. Switching practice or signing in as someone else in
one tab reloads the other tabs in that practice or as that person.
Signing out, **Sign out everywhere else**, a password change, a two-step reset and being blocked end
sessions at once. HQ always stays signed in for 7 days without use.

### Working in several practices

One account can belong to several practices, with a different role in each. An invite to an existing
account waits under **Invitations** on the Account page until you accept it; the practice sees your
account only after that.

- When you belong to more than one, the practice's name under **Bodha Assure** at the top of the sidebar
  is a menu: choose another practice to switch. The account menu also lists each practice with your role
  there.
- Switching may ask for your two-step code if the other practice requires it for your role, or if you are an
  organization admin.
- **Leave** a practice from the account menu or your Account page. **New practice** starts another
  practice, on a free trial, with you as its admin (when self sign-up is available).

### The first sign-in tour

The first time you sign in, a short tour walks through each sidebar entry you can open (**Next**,
**Back**, **Skip tour**, **Done**). **Take the tour** in the account menu or on Help shows it again.

### Getting help

**Help** in the sidebar has the guides for your role: **Upload notes**, **Review notes**, **Ask the
provider**, **Compliance**, **Billing**, **Two-step verification and recovery codes** and **Keyboard
shortcuts**. For a locked account or lost two-step device, ask your practice admin. An admin who is
locked out can ask Bodha HQ for a password reset. **Contact sales** on the Plan tab reaches Bodha about
plans.
