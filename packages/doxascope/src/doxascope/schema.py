"""Pydantic schema for the doxascope JSON data format.

This defines the contract between the collection side (metta/doxascope/collect.py)
and the analysis side (this package). The JSON file format is versioned — the
schema_version field allows future evolution without breaking old data files.
"""

from typing import Optional

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0"


class ComponentMetadata(BaseModel):
    """Describes one component of the memory vector (e.g. an LSTM layer)."""

    name: str
    size: int


class AgentRecord(BaseModel):
    """Per-agent data at a single timestep."""

    agent_id: int
    memory_vector: list[float]
    position: tuple[int, int]
    inventory: dict[str, int] = Field(default_factory=dict)
    policy_type: str = ""
    stack_output: Optional[list[float]] = None
    stats: Optional[dict[str, float]] = None


class TimestepData(BaseModel):
    """All agent records for one simulation timestep."""

    timestep: int
    agents: list[AgentRecord]


class FileMetadata(BaseModel):
    """Top-level metadata block in a doxascope JSON file."""

    simulation_id: str = ""
    resource_names: Optional[list[str]] = None
    agent_stat_keys: Optional[list[str]] = None
    component_metadata: Optional[list[ComponentMetadata]] = None
    schema_version: str = SCHEMA_VERSION


class DoxascopeFile(BaseModel):
    """Root schema for a doxascope JSON data file.

    Usage:
        data = DoxascopeFile.model_validate_json(path.read_text())
    """

    metadata: FileMetadata = Field(default_factory=FileMetadata)
    timesteps: list[TimestepData]
