import re
from typing import Any, ClassVar, Self
from uuid import UUID

from pydantic_core import core_schema
from sqlalchemy import Column, Computed, Text
from sqlalchemy.dialects.postgresql import DOMAIN
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field


class PrefixedId(str):
    prefix: ClassVar[str]
    domain_name: ClassVar[str]
    column_name: ClassVar[str]

    @classmethod
    def uuid_pattern(cls) -> str:
        return r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"

    @classmethod
    def pattern(cls) -> str:
        return rf"^{re.escape(cls.prefix)}{cls.uuid_pattern()}$"

    @classmethod
    def validate(cls, value: Any) -> Self:
        raw_value = str(value)
        if not raw_value.startswith(cls.prefix):
            raise ValueError(f"expected value starting with {cls.prefix!r}, got {raw_value!r}")
        uuid_value = UUID(raw_value.removeprefix(cls.prefix))
        return cls(f"{cls.prefix}{uuid_value}")

    @classmethod
    def generated_expr(cls, source_column: str = "id") -> str:
        return f"('{cls.prefix}' || {source_column}::text)::{cls.domain_name}"

    @classmethod
    def domain_check(cls) -> str:
        return f"VALUE ~ '{cls.pattern()}'"

    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        _source_type: Any,
        _handler: Any,
    ) -> core_schema.CoreSchema:
        return core_schema.no_info_after_validator_function(
            cls.validate,
            core_schema.str_schema(pattern=cls.pattern()),
            serialization=core_schema.to_string_ser_schema(),
        )


class PrefixedIdType(TypeDecorator):
    impl = Text
    cache_ok = True

    def __init__(self, id_cls: type[PrefixedId]) -> None:
        super().__init__()
        self.id_cls = id_cls

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(DOMAIN(self.id_cls.domain_name, Text(), create_type=False))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: Any, _dialect: Any) -> str | None:
        if value is None:
            return None
        return str(self.id_cls.validate(value))

    def process_result_value(self, value: str | None, _dialect: Any) -> PrefixedId | None:
        if value is None:
            return None
        return self.id_cls.validate(value)


def generated_prefixed_id_field(id_cls: type[PrefixedId], *, source_column: str = "id") -> Any:
    return Field(
        sa_column=Column(
            id_cls.column_name,
            PrefixedIdType(id_cls),
            Computed(id_cls.generated_expr(source_column), persisted=True),
            unique=True,
            nullable=False,
        )
    )
