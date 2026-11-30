"""Validated result from natural-language deadline resolution."""

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DeadlineResolution(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    local_due_at: str | None = Field(default=None, max_length=80)
    needs_clarification: bool = False
    clarification_question: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_resolution(self) -> "DeadlineResolution":
        if self.needs_clarification:
            if not self.clarification_question or self.local_due_at:
                raise ValueError("A clarification must include a question and no timestamp.")
        elif not self.local_due_at:
            raise ValueError("A resolved deadline requires a timestamp.")
        return self
