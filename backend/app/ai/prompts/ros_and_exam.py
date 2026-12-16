from __future__ import annotations

from app.codes.organ_systems import ORGAN_SYSTEMS

__all__ = ["ORGAN_SYSTEMS", "ROS_AND_EXAM"]

ROS_AND_EXAM = (
    """
## Review of systems and examination

Also return reviewOfSystems and examination, as this note documents them. Name organ systems only by these names: """
    + ", ".join(ORGAN_SYSTEMS)
    + """.
- reviewOfSystems: null when the note has no review of systems. systems lists every organ system the review covers,
  by a system named with its answer or by the symptoms asked about. bySystem is true when the review is written
  system by system, each system with its own answer. minimal is true when it covers one organ system or none, for
  example a single line such as "ROS: negative".
- examination: null when the note has no physical examination. systems lists every organ system examined with a
  physical finding; leave out a system marked deferred or not examined, and a system given only a vital sign.
  bySystem is true when the examination is written system by system, each system with its own findings. vitalsOnly
  is true when the examination records vital signs and nothing else.
"""
)
