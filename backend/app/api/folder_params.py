from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Query

from app.services.visit_folders import FOLDER_ID_LENGTH, DayRange, folder_range

__all__ = ["FolderDays", "folder_days"]


def folder_days(folder: Annotated[str | None, Query(max_length=FOLDER_ID_LENGTH)] = None) -> DayRange | None:
    return folder_range(folder) if folder else None


FolderDays = Annotated[DayRange | None, Depends(folder_days)]
