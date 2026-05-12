from __future__ import annotations

from typing import Any

from metta.app_backend.models.container_images import ContainerImageId


def manifest_container_image_ids(value: Any) -> list[ContainerImageId]:
    image_ids: list[ContainerImageId] = []

    def visit(item: Any) -> None:
        if isinstance(item, str):
            if item.startswith(ContainerImageId.prefix):
                image_id = ContainerImageId(item)
                if image_id not in image_ids:
                    image_ids.append(image_id)
            return
        if isinstance(item, list):
            for element in item:
                visit(element)
            return
        if isinstance(item, dict):
            for element in item.values():
                visit(element)

    visit(value)
    return image_ids
