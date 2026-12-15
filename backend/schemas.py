import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator

Role = Literal["admin", "member"]
Status = Literal["todo", "progress", "review", "done"]
MAX_SQLITE_ID = 2**63 - 1
UserId = Annotated[int, Field(strict=True, ge=1, le=MAX_SQLITE_ID)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
Category = Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)]
CommentText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


def normalize_email(value: str) -> str:
    email = value.casefold()
    if not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", email):
        raise ValueError("Введите корректный email.")
    return email


def require_iso_date(value: object) -> object:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Укажите дату в формате ГГГГ-ММ-ДД.")
    return value


Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=254), AfterValidator(normalize_email)]
DueDate = Annotated[date, BeforeValidator(require_iso_date)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class ProfileUpdate(Input):
    name: Name


class UserSummary(BaseModel):
    id: int
    name: str
    active: bool


class User(UserSummary):
    email: str
    role: Role


class UserCreate(Input):
    name: Name
    email: Email
    password: Annotated[str, StringConstraints(min_length=8, max_length=128)]
    role: Role = "member"
    active: Annotated[bool, Field(strict=True)] = True


class UserUpdate(Input):
    role: Role | None = None
    active: Annotated[bool, Field(strict=True)] | None = None

    @field_validator("role", "active")
    @classmethod
    def reject_null(cls, value: str | bool | None) -> str | bool:
        if value is None:
            raise ValueError("Укажите значение поля.")
        return value


class TaskCreate(Input):
    title: Title
    description: Description = ""
    category: Category = ""
    status: Status = "todo"
    assignee_id: UserId | None = None
    due_date: DueDate | None = None


class TaskUpdate(Input):
    title: Title | None = None
    description: Description | None = None
    category: Category | None = None
    status: Status | None = None
    assignee_id: UserId | None = None
    due_date: DueDate | None = None

    @field_validator("title", "description", "category", "status")
    @classmethod
    def reject_null(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Укажите значение поля.")
        return value


class Task(BaseModel):
    id: int
    title: str
    description: str
    category: str
    status: Status
    assignee_id: int | None
    due_date: date | None
    author_id: int
    created_at: datetime
    updated_at: datetime
    archived: bool
    comment_count: int


class CommentCreate(Input):
    text: CommentText


class Comment(BaseModel):
    id: int
    text: str
    author_id: int
    created_at: datetime
