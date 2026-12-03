import re
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")


def _check_color(value: str) -> str:
    if not COLOR_PATTERN.fullmatch(value):
        raise ValueError("color must be a six-digit hex value")
    return value.lower()


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    color: str = "#d94b3d"

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("project name is required")
        return value

    _color = field_validator("color")(_check_color)


class ProjectPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    color: Optional[str] = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("project name is required")
        return value

    @field_validator("color")
    @classmethod
    def clean_color(cls, value: Optional[str]) -> Optional[str]:
        return _check_color(value) if value is not None else None


class LabelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    color: str = "#8b5cf6"

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("label name is required")
        return value

    @field_validator("color")
    @classmethod
    def clean_color(cls, value: str) -> str:
        return _check_color(value)


class LabelPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=40)
    color: Optional[str] = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("label name is required")
        return value

    @field_validator("color")
    @classmethod
    def clean_color(cls, value: Optional[str]) -> Optional[str]:
        return _check_color(value) if value is not None else None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    priority: int = Field(default=4, ge=1, le=4)
    project_id: Optional[int] = None
    label_ids: list[int] = Field(default_factory=list)
    local_due_date: Optional[date] = None
    due_at_utc: Optional[datetime] = None
    is_all_day: bool = False
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=1440)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("task title is required")
        return value

    @field_validator("due_at_utc")
    @classmethod
    def require_offset(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is not None and value.utcoffset() is None:
            raise ValueError("scheduled time must include a timezone offset")
        return value


class TaskPatch(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    done: Optional[bool] = None
    priority: Optional[int] = Field(default=None, ge=1, le=4)
    project_id: Optional[int] = None
    label_ids: Optional[list[int]] = None
    local_due_date: Optional[date] = None
    due_at_utc: Optional[datetime] = None
    is_all_day: Optional[bool] = None
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=1440)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("task title is required")
        return value

    @field_validator("due_at_utc")
    @classmethod
    def require_offset(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is not None and value.utcoffset() is None:
            raise ValueError("scheduled time must include a timezone offset")
        return value


class TaskComplete(BaseModel):
    done: bool


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    color: str


class LabelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    color: str


class TaskOut(BaseModel):
    id: int
    title: str
    description: str
    done: bool
    priority: int
    project_id: Optional[int]
    labels: list[LabelOut]
    local_due_date: Optional[date]
    due_at_utc: Optional[datetime]
    is_all_day: bool
    duration_minutes: Optional[int]
    updated_at_utc: datetime
    schedule_updated_at_utc: datetime
    google_event_linked: bool
    google_sync_suppressed: bool
