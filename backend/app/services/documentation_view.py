from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.codes.organ_systems import MINIMAL_EXAM_SYSTEMS

__all__ = ["documentation_view"]

ROS_KEY, EXAM_KEY = "reviewOfSystems", "examination"


def documentation_view(audit: Any) -> dict[str, Any] | None:
    if not isinstance(audit, Mapping) or (ROS_KEY not in audit and EXAM_KEY not in audit):
        return None
    return {"ros": _ros_view(audit.get(ROS_KEY)), "exam": _exam_view(audit.get(EXAM_KEY))}


def _systems(measure: Mapping[str, Any]) -> list[str]:
    found = measure.get("systems")
    return [str(system) for system in found] if isinstance(found, list) else []


def _ros_view(ros: Any) -> dict[str, Any] | None:
    if not isinstance(ros, Mapping):
        return None
    systems = _systems(ros)
    return {
        "systems": systems,
        "count": len(systems),
        "minimal": bool(ros.get("minimal")),
        "by_system": bool(ros.get("bySystem")),
    }


def _exam_view(exam: Any) -> dict[str, Any] | None:
    if not isinstance(exam, Mapping):
        return None
    systems = _systems(exam)
    return {
        "systems": systems,
        "count": len(systems),
        "vitals_only": bool(exam.get("vitalsOnly")),
        "minimal": 0 < len(systems) <= MINIMAL_EXAM_SYSTEMS,
        "by_system": bool(exam.get("bySystem")),
    }
