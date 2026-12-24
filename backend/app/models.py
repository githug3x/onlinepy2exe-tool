"""Request / response schemas and internal build request objects."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field


class VersionInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_version: str = "1.0.0.0"
    product_version: str = "1.0.0.0"
    company: str = ""
    product_name: str = ""
    file_description: str = ""
    copyright: str = ""


class BuildOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exe_name: str = "app"
    console: bool = True
    onefile: bool = True
    clean: bool = True
    uac_admin: bool = False
    optimize: int = Field(default=0, ge=0, le=2)
    auto_install: bool = True
    hidden_imports: list[str] = Field(default_factory=list)
    collect_all: list[str] = Field(default_factory=list)
    extra_packages: list[str] = Field(default_factory=list)
    version_info: VersionInfo = Field(default_factory=VersionInfo)


@dataclass
class DataFile:
    filename: str
    target_path: str
    content: bytes


@dataclass
class BuildRequest:
    code: str
    source_name: str
    options: BuildOptions
    icon: bytes | None = None
    icon_name: str = ""
    data_files: list[DataFile] = field(default_factory=list)
    client_ip: str = "unknown"
