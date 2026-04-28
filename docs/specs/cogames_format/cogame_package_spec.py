from typing import Any, Literal

from pydantic import BaseModel, Field

Identifier = str
PackageRef = str
NonEmptyString = str

Direction = Literal["input", "output", "duplex"]
LocationKind = Literal["package", "url"]
MessageEncoding = Literal["json", "bytes", "text"]


class LocationSpec(BaseModel):
    kind: LocationKind
    uri: NonEmptyString

    @classmethod
    def package(cls, path: str):
        return cls(kind="package", uri=path)

    @classmethod
    def url(cls, uri: str):
        return cls(kind="url", uri=uri)


class ConfigFieldSpec(BaseModel):
    name: Identifier
    type: NonEmptyString
    required: bool = False
    description: NonEmptyString | None = None
    default: Any = None


class ConfigSpec(BaseModel):
    fields: list[ConfigFieldSpec] = Field(default_factory=list)
    deterministic_fields: list[Identifier] = Field(default_factory=list)
    allow_extra_fields: bool = False
    description: NonEmptyString | None = None


class DeveloperSpec(BaseModel):
    location: LocationSpec
    name: NonEmptyString | None = None
    contact: NonEmptyString | None = None


class GameSpec(BaseModel):
    name: Identifier
    title: NonEmptyString
    summary: NonEmptyString
    rules: LocationSpec
    min_players: int
    max_players: int
    roles: list[Identifier]
    config: ConfigSpec = Field(default_factory=ConfigSpec)


class PayloadSpec(BaseModel):
    encoding: MessageEncoding
    schema_ref: LocationSpec
    message: Identifier | None = None
    fixed_size_bytes: int | None = None
    max_size_bytes: int | None = None
    content_type: NonEmptyString | None = None


class MessageSpec(BaseModel):
    name: Identifier
    flow: NonEmptyString
    payload: PayloadSpec
    description: NonEmptyString | None = None


class FormatSpec(BaseModel):
    name: Identifier
    transport: NonEmptyString
    messages: list[MessageSpec] = Field(default_factory=list)
    description: NonEmptyString | None = None


class WireFormatSpec(FormatSpec):
    pass


class StateFormatSpec(FormatSpec):
    pass


class ExperienceFormatSpec(FormatSpec):
    pass


class ScoreFormatSpec(FormatSpec):
    pass


class CogameFormats(BaseModel):
    wire: WireFormatSpec
    state: StateFormatSpec
    experience: ExperienceFormatSpec
    score: ScoreFormatSpec


class ExecutablePortSpec(BaseModel):
    name: Identifier
    direction: Direction
    format: Identifier
    endpoint: NonEmptyString | None = None
    description: NonEmptyString | None = None


class ExecutableSpec(BaseModel):
    artifact: LocationSpec
    command: list[NonEmptyString] | None = None
    config_delivery: NonEmptyString = "none"
    ports: list[ExecutablePortSpec] = Field(default_factory=list)


class CogameExecutables(BaseModel):
    server: ExecutableSpec
    observer: ExecutableSpec
    client: ExecutableSpec
    judge: ExecutableSpec


class CogamePackageSpec(BaseModel):
    kind: Literal["CogamePackage"] = "CogamePackage"
    developer: DeveloperSpec
    game: GameSpec
    executables: CogameExecutables
    formats: CogameFormats


class PortRef(BaseModel):
    ant: Identifier
    port: Identifier


class EdgeSpec(BaseModel):
    source: PortRef
    target: PortRef
    format: Identifier


class AntNodeSpec(BaseModel):
    id: Identifier
    kind: Identifier
    package: PackageRef | None = None
    executable: Identifier | None = None
    ports: list[Identifier] = Field(default_factory=list)


class EpisodeGraphSpec(BaseModel):
    kind: Literal["EpisodeGraph"] = "EpisodeGraph"
    id: Identifier
    cogame_package: PackageRef
    config: dict[str, Any] = Field(default_factory=dict)
    nodes: list[AntNodeSpec] = Field(default_factory=list)
    edges: list[EdgeSpec] = Field(default_factory=list)
