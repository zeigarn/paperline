"""From field definitions to a JSON Schema, and from the text of a model to checked values."""

from collections.abc import Sequence
from typing import Annotated, Any, Literal, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    ValidationError,
    create_model,
)

from paperline.domain.node_types import AiClassify, AiExtract, ColumnField, ExtractField
from paperline.domain.values import is_blank, parse_date, parse_decimal

LONGEST_ROWS = 200

Text = Annotated[str, StringConstraints(max_length=2000)]


class _Answer(BaseModel):
    # Without `strict`, a model could answer 5 for a text and we would not notice.
    model_config = ConfigDict(extra="forbid", strict=True)


def _empty_to_none(value: Any) -> Any:
    return None if is_blank(value) else value


def _amount(value: str | None) -> str | None:
    """1.234,56 becomes 1234.56. An unclear amount stays as it is: a rule or a person decides."""
    number = parse_decimal(value)
    return str(number) if number is not None else _empty_to_none(value)


def _day(value: str | None) -> str | None:
    day = parse_date(value)
    return day.isoformat() if day is not None else _empty_to_none(value)


_TYPES: dict[str, tuple[Any, str]] = {
    "text": (Annotated[Text | None, AfterValidator(_empty_to_none)], ""),
    "decimal": (
        Annotated[Text | None, AfterValidator(_amount)],
        "A number without currency. Use a point for decimals and no thousands separator,"
        " for example 1234.56.",
    ),
    "date": (Annotated[Text | None, AfterValidator(_day)], "A date as YYYY-MM-DD."),
    "boolean": (bool | None, ""),
}


def _field(field: ExtractField | ColumnField) -> tuple[Any, Any]:
    if isinstance(field, ExtractField) and field.type == "choice":
        kind: Any = Literal[tuple(field.choices)] | None
        hint = ""
    elif isinstance(field, ExtractField) and field.type == "list":
        kind = Annotated[list[_model("Row", field.columns)], Field(max_length=LONGEST_ROWS)]  # type: ignore[misc]
        hint = "One entry per line. An empty list if there is none."
    else:
        kind, hint = _TYPES[field.type]
    description = " ".join(
        part for part in (field.description, hint, "null if the document does not say it.") if part
    )
    # Every field is required, so the model has to say null instead of leaving it out silently.
    return (kind, Field(alias=field.key, description=description))


def _model(name: str, fields: Sequence[ExtractField | ColumnField]) -> type[BaseModel]:
    # The name of a field is only an alias. As an attribute, "model_dump" would hide a method.
    definitions: Any = {f"field_{i}": _field(field) for i, field in enumerate(fields)}
    return cast(type[BaseModel], create_model(name, __base__=_Answer, **definitions))


def extraction_model(config: AiExtract) -> type[BaseModel]:
    return _model("Fields", config.fields)


def classification_model(config: AiClassify) -> type[BaseModel]:
    names: Any = Literal[tuple(label.name for label in config.labels)]
    return cast(
        type[BaseModel],
        create_model(
            "Classification",
            __base__=_Answer,
            label=(names, Field(description="The label that fits best.")),
            reason=(
                Annotated[str, StringConstraints(max_length=500)],
                Field(description="One short sentence that explains the choice."),
            ),
        ),
    )


def read_answer(model: type[BaseModel], text: str) -> tuple[dict[str, JsonValue] | None, str]:
    """Returns the values, or None and a description of the problems for the model."""
    try:
        return model.model_validate_json(text).model_dump(mode="json", by_alias=True), ""
    except ValidationError as error:
        problems = [
            f"{'.'.join(map(str, item['loc'])) or 'answer'}: {item['msg']}"
            for item in error.errors(include_url=False, include_input=False)[:10]
        ]
        return None, "; ".join(problems)
