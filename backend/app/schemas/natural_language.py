"""Validated intermediate representation for natural-language assignment requests."""
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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

    @field_validator(
        "title",
        "instructions",
        "classroom_reference",
        "due_date_phrase",
        "clarification_question",
        mode="before",
    )
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @model_validator(mode="after")
    def require_question_when_clarification_needed(self) -> "AssignmentIntent":
        if self.needs_clarification and not self.clarification_question:
            raise ValueError(
                "clarification_question is required when needs_clarification is true"
            )
        return self
