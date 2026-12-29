"""Pydantic request models."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .services.validation import parse_iso_date


class ActivityPayload(BaseModel):
    """Body for creating or updating an activity."""

    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)

    date: str
    title: str
    category: str
    participants: int = Field(ge=0)
    volunteers: int = Field(ge=0)
    volunteer_hours: float = Field(ge=0)
    notes: str = ""

    @field_validator("date")
    @classmethod
    def _validate_date(cls, value: str) -> str:
        try:
            parse_iso_date(value)
        except ValueError as exc:
            raise ValueError("日期格式無效，須為 YYYY-MM-DD") from exc
        return value

    @field_validator("title", "category")
    @classmethod
    def _validate_required_text(cls, value: str) -> str:
        if not value:
            raise ValueError("此欄位不可為空")
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def _normalise_notes(cls, value: Any) -> Any:
        return "" if value is None else value

    @model_validator(mode="after")
    def _validate_cross_field(self) -> "ActivityPayload":
        if self.volunteers == 0 and self.volunteer_hours > 0:
            raise ValueError("義工人數為 0 但義工時數大於 0")
        return self


class ReportGenerateRequest(BaseModel):
    """Body for ``POST /api/reports/generate``."""

    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)

    period_start: str = Field(alias="from")
    period_end: str = Field(alias="to")
    title: str | None = None
    actor: str | None = None

    @field_validator("period_start", "period_end")
    @classmethod
    def _validate_date(cls, value: str) -> str:
        try:
            parse_iso_date(value)
        except ValueError as exc:
            raise ValueError("日期格式無效，須為 YYYY-MM-DD") from exc
        return value

    @model_validator(mode="after")
    def _validate_order(self) -> "ReportGenerateRequest":
        if self.period_start > self.period_end:
            raise ValueError("開始日期不可晚於結束日期")
        return self


class ReportUpdateRequest(BaseModel):
    """Body for ``PUT /api/reports/{id}``."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = None
    content: dict[str, Any] | None = None
    actor: str | None = None

    @model_validator(mode="after")
    def _require_update(self) -> "ReportUpdateRequest":
        if self.title is None and self.content is None:
            raise ValueError("至少需要提供 title 或 content")
        return self


class ApproveRequest(BaseModel):
    """Body for ``POST /api/reports/{id}/approve``."""

    model_config = ConfigDict(str_strip_whitespace=True)

    approved_by: str

    @field_validator("approved_by")
    @classmethod
    def _validate_approver(cls, value: str) -> str:
        if not value:
            raise ValueError("批准人姓名不可為空")
        return value
