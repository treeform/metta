from pydantic import BaseModel, Field
from pydantic_core import PydanticUndefined

from metta.common.tool.schema import extract_schema, serialize_default


class _SchemaModel(BaseModel):
    required_value: int
    optional_value: int | None = None
    factory_value: list[int] = Field(default_factory=list)


def test_serialize_default_handles_pydantic_undefined() -> None:
    assert serialize_default(PydanticUndefined) is None


def test_extract_schema_omits_pydantic_undefined_defaults() -> None:
    schema = extract_schema(_SchemaModel)

    assert schema["required_value"]["default"] is None
    assert schema["required_value"]["required"] is True
    assert schema["optional_value"]["default"] is None
    assert schema["optional_value"]["required"] is False
