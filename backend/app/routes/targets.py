from fastapi import APIRouter, HTTPException

from ..models import Target, TargetCreate
from .. import store

router = APIRouter(prefix="/api/targets", tags=["targets"])


@router.get("", response_model=list[Target])
def list_targets() -> list[Target]:
    return store.list_targets()


@router.post("", response_model=Target, status_code=201)
def create_target(payload: TargetCreate) -> Target:
    if payload.type == "http" and not payload.http:
        raise HTTPException(422, "http target requires an `http` spec")
    if payload.type == "provider" and not payload.provider:
        raise HTTPException(422, "provider target requires a `provider` spec")
    return store.create_target(payload)


@router.get("/{target_id}", response_model=Target)
def get_target(target_id: int) -> Target:
    t = store.get_target(target_id)
    if not t:
        raise HTTPException(404, "target not found")
    return t


@router.put("/{target_id}", response_model=Target)
def update_target(target_id: int, payload: TargetCreate) -> Target:
    if payload.type == "http" and not payload.http:
        raise HTTPException(422, "http target requires an `http` spec")
    if payload.type == "provider" and not payload.provider:
        raise HTTPException(422, "provider target requires a `provider` spec")
    updated = store.update_target(target_id, payload)
    if not updated:
        raise HTTPException(404, "target not found")
    return updated


@router.delete("/{target_id}", status_code=204)
def delete_target(target_id: int) -> None:
    store.delete_target(target_id)
