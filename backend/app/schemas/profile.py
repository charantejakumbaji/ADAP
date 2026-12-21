from decimal import Decimal
from typing import Annotated

from pydantic import (
    BaseModel, ConfigDict, Field, StringConstraints, field_serializer, field_validator, model_validator,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Year = Annotated[int, Field(strict=True, ge=1, le=6)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Tags = Annotated[list[Tag], Field(max_length=20)]


class ProfileFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    cgpa: Decimal | None = Field(default=None, ge=0, le=10, decimal_places=2)
    graduation_year: int | None = Field(default=None, strict=True, ge=2000, le=2100)
    active_backlogs: int | None = Field(default=None, strict=True, ge=0, le=100)
    skills: Tags = Field(default_factory=list)
    interests: Tags = Field(default_factory=list)
    career_goals: str = Field(default="", max_length=500)

    @field_validator("skills", "interests")
    @classmethod
    def unique_tags(cls, values: list[str]) -> list[str]:
        if len({value.casefold() for value in values}) != len(values):
            raise ValueError("Enter each item only once.")
        return values

    @field_validator("college", "department", "career_goals", "skills", "interests", check_fields=False)
    @classmethod
    def no_null_bytes(cls, values):
        for value in values if isinstance(values, list) else [values]:
            if value and "\x00" in value:
                raise ValueError("Remove invalid characters.")
        return values


class ProfileCreate(ProfileFields):
    college: Name
    department: Name
    academic_year: Year


class ProfilePatch(ProfileFields):
    college: Name | None = None
    department: Name | None = None
    academic_year: Year | None = None

    @model_validator(mode="after")
    def require_valid_edits(self):
        if not self.model_fields_set:
            raise ValueError("Choose at least one field to update.")
        for field in {"college", "department", "academic_year"} & self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError("College, department and academic year cannot be cleared.")
        return self


class ProfileView(ProfileCreate):
    model_config = ConfigDict(from_attributes=True)
    version: int
    profile_complete: bool

    # Keep the API contract numeric while the database stores exact decimals.
    @field_serializer("cgpa")
    def serialize_cgpa(self, value: Decimal | None) -> float | None:
        return float(value) if value is not None else None
