"""Workflows to start from. Adding a file here is enough, no code depends on their content."""

import json
from importlib import resources

from pydantic import BaseModel

from paperline.domain.graph import Graph


class Template(BaseModel):
    key: str
    name: str
    description: str
    graph: Graph


def load_templates() -> list[Template]:
    files = sorted(resources.files(__name__).iterdir(), key=lambda file: file.name)
    return [
        Template(key=file.name.removesuffix(".json"), **json.loads(file.read_text("utf-8")))
        for file in files
        if file.name.endswith(".json")
    ]
