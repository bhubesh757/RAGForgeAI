"""Node type catalog endpoint (the frontend palette is generated from it)."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.auth.dependencies import CurrentUser
from app.nodes.contract import NodeDefinition
from app.nodes.registry import get_node_registry

router = APIRouter(tags=["nodes"])


class NodeDefinitionList(BaseModel):
    """List wrapper for node definitions."""

    items: list[NodeDefinition]


@router.get("/node-types", response_model=NodeDefinitionList)
async def list_node_types(_user: CurrentUser) -> NodeDefinitionList:
    """Return every registered node definition with its JSON-Schema config."""
    return NodeDefinitionList(items=get_node_registry().definitions())
