# 0072 A refined assessment and plan for the coder, never for the provider

Date: 2026-11-30

Context: in the 28 November review Dr A K pointed at the old platform's "Refined Assessment & Plan" block
and asked for the same next to the CDI questions: the note's assessment and plan as it could read, so the
coder sees at a glance what the documentation lacks. Bodha showed suggested wording under each finding but
no rewritten assessment and plan.

## Choice

- **One more CDI field.** `CDIGapScanOutput.refinedAssessmentPlan` (text, empty by default so readings
  stored before it still validate) comes from the same bundled call. The CDI prompt asks for one numbered
  line per assessed problem in the note's order with its plan, built only from facts the note documents;
  every missing detail (type, stage, acuity, cause, laterality, control status, the drug managed and the
  decision about it, the finding behind a diagnosis) is a bracketed placeholder naming what is missing,
  never a guessed value; no codes, levels, money or reimbursement words. `PROMPT_VERSION` 2026.11.10.
- **A fail-closed check.** `ai.cdi.coder_reference` keeps the text with its line breaks and drops it, with
  a warning in the log, when it names an E/M code (`99xxx`), a dotted ICD-10-CM code, a dollar amount,
  reimbursement, a level of service or a billing level. Clinical values such as "B12" or a dose stay.
- **Stored and sent like the rest of CDI.** It is part of the analysis report, so every reading keeps its
  own text (append-only). The note view sends `analysis.cdi.refinedAssessmentPlan`; without the CDI check
  the reading has no CDI part and nothing is sent or shown.
- **Shown to the coder only.** The review's Questions group ends with "Refined assessment and plan": the
  text with each placeholder highlighted, and Copy. It is never sent to the provider, never put in a
  question and never written into an addendum. Showing a provider the documentation the coder would like
  to read is a leading query under the AHIMA/ACDIS practice Bodha follows; the provider answers neutral
  questions and the addendum is built only from those answers. The coder may use it to choose which
  questions to send and to explain a finding, not as text for the provider to sign.
- **Demo answers.** The demo model writes one line per diagnosis it names, with a control-status
  placeholder when it also asks a question, so the screens and journeys have a refined plan to show.
