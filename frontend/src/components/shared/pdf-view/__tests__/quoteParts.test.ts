import { describe, expect, it } from "vitest";
import { quoteParts, wordIndex } from "../quoteParts";

function partsIn(text: string, quote: string): string[] {
  return quoteParts(wordIndex(text), quote).map((span) => text.slice(span.start, span.end));
}

describe("quoteParts", () => {
  it("takes a run of the quote's words that is at least four words and two fifths of the quote", () => {
    const text = "Denies chest pain at night.";

    expect(partsIn(text, "chest pain at night with sweating relieved by rest today")).toEqual(["chest pain at night"]);
    expect(partsIn(text, "chest pain at night with sweating relieved by rest and nitroglycerin")).toEqual([]);
    expect(partsIn(text, "chest pain at noon daily")).toEqual([]);
  });

  it("takes the longest run first, then the longest run of the words still left, never one word twice", () => {
    const text = "Start the new plan. Next visit: the new plan today and tomorrow.";

    expect(partsIn(text, "start the new plan today and tomorrow")).toEqual(["the new plan today and tomorrow"]);
  });

  it("takes every run that is long enough, so the two halves of a sentence are both found", () => {
    const text = "Continue lisinopril 20 mg daily BP 150/90 and recheck in two weeks Pulse 88";

    expect(partsIn(text, "continue lisinopril 20 mg daily and recheck in two weeks")).toEqual([
      "Continue lisinopril 20 mg daily",
      "and recheck in two weeks",
    ]);
  });

  it("draws the longest part at every place it occurs, as a whole quote is", () => {
    const text = "Lungs clear to auscultation bilaterally. Heart regular. Lungs clear to auscultation bilaterally.";

    expect(partsIn(text, "lungs clear to auscultation bilaterally without wheezes")).toEqual([
      "Lungs clear to auscultation bilaterally",
      "Lungs clear to auscultation bilaterally",
    ]);
  });

  it("draws another part that occurs twice only where it is nearest the longest part", () => {
    const text =
      "HPI: Patient denies chest pain shortness of breath today. She reports fatigue for two weeks and poor appetite. " +
      "ROS: Cardiac: patient denies chest pain shortness of breath. Skin: no rash.";
    const quote = "patient denies chest pain shortness of breath, reports fatigue for two weeks and poor appetite";

    expect(partsIn(text, quote)).toEqual([
      "reports fatigue for two weeks and poor appetite",
      "Patient denies chest pain shortness of breath",
    ]);
  });

  it("looks both ways from the longest part for the nearest place of another part", () => {
    const text =
      "ROS: Patient denies chest pain shortness of breath. Exam: lungs clear, heart regular, abdomen soft. " +
      "HPI: she reports fatigue for two weeks and poor appetite. On review the patient denies chest pain shortness of breath.";
    const quote = "reports fatigue for two weeks and poor appetite, patient denies chest pain shortness of breath";

    expect(partsIn(text, quote)).toEqual([
      "reports fatigue for two weeks and poor appetite",
      "patient denies chest pain shortness of breath",
    ]);
  });

  it("never joins two words across a missing space", () => {
    expect(partsIn("Bloodpressure is above goal today.", "blood pressure is above goal today")).toEqual(["is above goal today"]);
  });

  it("folds case, punctuation and a word hyphenated at a line end as the whole quote matcher does", () => {
    const text = "CHRONIC hyper-\ntension, well-controlled. BP 128/80\non lisinopril.";

    expect(partsIn(text, "chronic hypertension well controlled on lisinopril")).toEqual(["CHRONIC hyper-\ntension, well-controlled"]);
  });

  it("finds nothing for an empty quote", () => {
    expect(partsIn("Denies chest pain at night.", "  ")).toEqual([]);
  });
});
