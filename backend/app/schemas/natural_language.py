"""Validated intermediate representation for natural-language assignment requests."""
from pydantic import BaseModel, ConfigDict, Field, field_validator


class AssignmentIntent(BaseModel):
    """An LLM proposal; it is not itself permission to create an assignment."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=2, max_length=200)
    instructions: str | None = Field(default=None, min_length=1, max_length=20000)
    classroom_reference: str | None = Field(default=None, max_length=160)
    target_type: str = Field(default="class", pattern="^(class|individual|group)$")
    due_date_phrase: str | None = Field(default=None, max_length=200)
    needs_clarification: bool = False
    clarification_question: str | None = Field(default=None, max_length=500)

    @field_validator("title", "instructions", "classroom_reference", "due_date_phrase", "clarification_question")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("needs_clarification")
    @classmethod
    def require_question_when_clarification_needed(cls, value: bool, info):
        # The cross-field invariant is checked by the service after model validation.
        return value
