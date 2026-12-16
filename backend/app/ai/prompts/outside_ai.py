from __future__ import annotations

__all__ = ["OUTSIDE_AI_TASK"]

OUTSIDE_AI_TASK = """
# 8. OUTSIDE AI TOOL

outsideAiTool says whether this note was drafted in a public AI chatbot (such as ChatGPT, Gemini, Claude, Copilot,
Perplexity, DeepSeek, Grok, Le Chat, Meta AI or Poe) and then pasted or printed into the record, which may mean
patient details went to a service with no business associate agreement.
- drafted is true only when the note itself shows it: the chatbot's name or web address in a printed page header
  or footer, or the chatbot's own replies left in the text ("Certainly! Here is ...", "I hope this helps", "As an
  AI ..."). Chat formatting carried over as plain text (markdown headings, ** bold markers, pasted tables, long runs
  of em dashes) counts only together with another of these signs.
- drafted is false for a note that only mentions AI as a clinical or social topic, for an EHR's own templates,
  dictation or ambient scribe, and whenever the signs are unclear. Never guess.
- quote is the exact words of the note that show it most clearly, copied character for character, at most 120
  characters; empty when drafted is false.
Return outsideAiTool with the other audit fields.
"""
