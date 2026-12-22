export type HelpSectionKey =
  | "upload"
  | "review"
  | "tabs"
  | "ask"
  | "compliance"
  | "audit"
  | "auditReview"
  | "visitLevels"
  | "billing"
  | "security"
  | "appearance"
  | "shortcuts";

export const HELP_TEXT = {
  pageTitle: "Help",
  title: "Help",
  sections: {
    upload: {
      title: "Upload notes",
      paragraphs: [
        "Drop visit notes (PDF or Word .docx) anywhere in Bodha, or choose them on Upload notes. Bodha reads page one of each file and fills in the provider, date of service, place, patient and, when it can tell, the payor.",
        "When Google Drive is set up, choose Connect Google Drive once and allow access. After that, Choose from Google Drive opens your Drive: select notes or whole folders and Bodha fetches them in your browser. A folder Google will not list asks you to open it and select its files.",
        "Check each file's details and billed codes, change anything that is wrong, choose a payor when you know it, then start reading. Bodha reads every note and places it in a list.",
        "A file named date - patient - billed CPT, such as 2026-11-25 - REYES MARISOL - 99215.pdf, also fills in the patient and the billed code.",
        "Notes can also arrive by email, from a watched folder or from your EHR once an admin sets these up in Practice setup.",
        "A note is due 48 hours after its day of service ends.",
      ],
    },
    review: {
      title: "Review notes",
      paragraphs: [
        "The review queue lists open notes by due time in five lists: Ready to approve, Needs a coder, Questions to send, Waiting on provider and Compliance.",
        "Open a note to see each suggested code beside the evidence in the note. Accept or keep each suggestion and the claim updates as you decide.",
        "Approve when the claim is right. Notes whose codes already match the note can be approved together from the queue.",
        "Assign notes to yourself, or as an admin to anyone, and choose Mine to see only your notes. The daily summary email is turned on or off on your Account page, under your name in the sidebar.",
        "Search finds any note, including approved and exported ones, by patient, provider, file name or billed or final code.",
      ],
    },
    tabs: {
      title: "A note's tabs",
      paragraphs: [
        "Overview shows the suggested visit code beside the billed one, and where the billed code came from: the upload, the note or a coder. A code read from the note is never approved by Bodha on its own; a person confirms it. Why says how the level was reached, with each table of the decision-making grid open to every item counted with its quote; what the next level needs stays folded. Changes follows with every change to the billed codes, the visit level's among them. Needs a decision, at the top, lists each change nobody has decided yet and anything that holds approval.",
        "Audit readiness has its own tab and also sits at the end of the Overview, below the note's comment: the compliance score, the required elements (with a short note when the review of systems names one system or none, the exam names one or two, or a system is examined by vital signs alone), the findings and risk areas, and the coding checks.",
        "CDI holds medical necessity, MEAT for each condition (Monitor, Evaluate, Assess, Treat), the specificity gaps, the codes documented but not billed with Add or Skip, guidance and the claim checks, all open.",
        "To fix gathers what the provider could fix, worded for the provider, in the order the provider reads it: missing from the note, medical necessity, specificity, findings, notes for the provider and questions, which opens with MEAT for each condition as CDI shows it. Specificity and findings say their request once with each item listed under it, as the provider sees them, and medical necessity adds what Bodha found weak in the note. Each section opens as you reach it. Everything is included until you choose Leave out, and that choice is kept. Ask for addendum sends what is included, at most ten written items at a time.",
        "History, at the end of the tab row, lists every reading, decision, request and change.",
      ],
    },
    ask: {
      title: "Ask the provider",
      paragraphs: [
        "When the note needs a detail only the provider can give, choose Ask for addendum and edit the questions. Questions stay non-leading and never mention payment.",
        "The provider gets one email from your practice each morning listing every note waiting on them; a request that holds the claim goes at once. They confirm a one-time code, which a remembered device skips, answer every note in one sitting and sign once. Each note gets its own signed addendum in the provider's words and Bodha reads it again.",
        "While a request is open the provider is reminded each morning. Remind sends one at most once a day and can extend the deadline by two days, once. A request expires after three days, and Ask again sends the same questions.",
        "The request shows its deadline, the reminders sent and whether the link was opened and verified. You are emailed when the provider answers or the request expires, unless you turn that off on your Account page.",
        "The provider answers each written item in their own words or marks it Doesn't apply, with a reason if they like. An item that doesn't apply adds nothing to the addendum.",
      ],
    },
    compliance: {
      title: "Compliance",
      paragraphs: [
        "A note goes to Compliance when someone flags it, when the billed visit is two or more levels too high, or when it carries a critical audit risk.",
        "Confirm the suggested code, ask the provider for an addendum, or keep the billed level with a reason. The person who flagged a note cannot clear it.",
      ],
    },
    audit: {
      title: "Bulk audit",
      paragraphs: [
        "Bulk audit reads a provider's past charts and reports on them. Nothing is sent to the provider or billed.",
        "Choose New project, name it, pick the provider, the billed codes and the dates, then choose a folder or files, or select them in Google Drive. A folder of month folders is listed month by month; notes already uploaded or billed only outside the codes are left out. A note with no codes is read, then set aside if the code written in it is outside the codes.",
        "Rules tells Bodha what to look for in this project: type or dictate it and choose Turn into rules. Bodha turns it into yes or no questions about each note, each one scoped to billed codes when you name them, and answers every approved question as it reads a note. Words Bodha cannot turn into a question propose nothing, so say them again more plainly. Each approved rule shows under Flags with the notes it flags and the notes it could not check, Rule in Notes lists them, and each note's Overview shows every rule under Rules with its answer.",
        "The project shows how many notes are read, the share at the right level, the notes billed higher and lower, the claims to revert as a Medicare national estimate, and coder agreement once you import coder levels.",
        "Open a note from the project's Notes or its Review panel to see it in note review. Decide the codes as for any note, then Confirm audit level records the audited level; the provider is never asked and no claim is made. Download report gives the project as a CSV file, and Close project ends it.",
      ],
    },
    auditReview: {
      title: "Bulk audit",
      paragraphs: [
        "Bulk audit lists the projects an admin or compliance officer started to check a provider's past charts. Nothing is sent to the provider or billed.",
        "Open a project and choose a row of its Review panel, such as Ready to confirm or Needs a coder. The review queue opens on that project's notes, with its lanes, samples and rounds.",
        "Review each note as usual, then Confirm audit level records the audited level. The provider is never asked and no claim is made. An audited note shows who confirmed it, and Reopen undoes it.",
      ],
    },
    visitLevels: {
      title: "Visit levels",
      paragraphs: [
        "Insights, Visit levels compares each provider's share of the highest nursing facility visit level (99310) with the practice's, by quarter or month.",
        "Open a provider to see the months behind the share. Patients seen often lists patients with six or more visits by one provider in a month; open one to see the visits, each a link to its note.",
      ],
    },
    billing: {
      title: "Billing",
      paragraphs: [
        "Billing, Ready to bill lists approved claims. Download them as a CSV file for your billing system, or, once your practice has connected a clearinghouse, send them as 837P claim files or download the 837P file. Every download and submission is recorded.",
        "A claim the clearinghouse or payor rejects comes back to Ready to bill with the reason, so it can be fixed and sent again.",
        "An approved note can be reopened until it has been exported or sent.",
      ],
    },
    security: {
      title: "Two-step verification and recovery codes",
      paragraphs: [
        "Some roles sign in with a six-digit code from an authenticator app as well as a password.",
        "When you set up two-step verification you get ten recovery codes. Each one works once in place of the six-digit code. Keep them somewhere safe.",
        "Make new recovery codes on your Account page with a current six-digit code. The old codes stop working.",
        "If you lose your phone, sign in with a recovery code and choose Set up a new phone. You get ten new recovery codes.",
        "If you lose both your device and your codes, ask an admin to reset your two-step verification.",
      ],
    },
    appearance: {
      title: "Appearance",
      paragraphs: [
        "Choose the theme (System, Light or Dark), the text size and Reduce motion under Appearance, in the menu under your name in the sidebar. The choice is yours alone and follows you to any computer you sign in on.",
      ],
    },
    shortcuts: {
      title: "Keyboard shortcuts",
      paragraphs: ["Press ? on any screen to see the shortcuts for that screen."],
    },
  } satisfies Record<HelpSectionKey, { title: string; paragraphs: readonly string[] }>,
} as const;
