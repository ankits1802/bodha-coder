# 0075 The practice's coding rules reach the engine, and reviewer commentary in a note is ignored

Date: 2026-11-30

Context: in the 28 November review Dr A K opened Setup and said a practice's coding rules belong at the back
end: "common codes … if she wants to check all these set of codes whether anything is being missed … so that
when the engine runs it'll check … modifier rules, we can put all these rules at the back end". Setup has
collected Coding rules (common codes, modifier rules, coding preferences) and Documentation rules (signature
policy, time documentation, medical necessity) since the first release, but nothing read them. His sample
notes also carried the manual team's findings pasted under the note, which the model could take for
documentation.

## Choice

- **Rules go with every read.** `services.practice_rules` turns the two Setup sections into
  `ReviewInputs.practice_rules` (each field on one line, at most 2000 characters), and the analysis context
  records them, so a reading can be traced to the rules it saw. The prompt quotes them as data in a PRACTICE
  RULES block that states they never change a task or relax a rule: CMS, AMA CPT, ICD-10-CM and NCCI rules and
  the documentation come first.
- **Listed codes are checked on every note.** The procedure codes named in Common codes
  (`codes.billing_codes.procedure_codes_named`) are the practice's watch list. The billed-code review returns
  `opportunities` for listed codes the note fully supports but the claim does not bill, with quotes. Bodha keeps
  one only when the practice listed it, it is not billed, it is not an E/M visit code (the visit level has its
  own task), it is on the CMS fee schedule list and it carries a quote. Each becomes a `code_review` add finding
  keyed `listed:<code>`, decided like an add-on code, unless another finding already proposes that code.
- **Commentary is not documentation.** Every read is told that findings tables, scores, coding suggestions and
  review notes added after the visit are not clinical documentation: never evidence, never adopted.
- **Prompt version 2026.11.11.**

Modifier rules, coding preferences and documentation policies are guidance only; no deterministic check reads
them, because they are free text. A structured editor for them would be a later decision.
