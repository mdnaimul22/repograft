from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.schema import (
    TunnelStatus, FunnelToggleRequest, FunnelToggleResponse,
    DirectoryBrowseResponse, PathValidationResult, PathValidateRequest,
)
from src.services import TunnelService, FilesystemService
from src.config import Settings, setup_logger
from .auth import require_auth

logger = setup_logger(Settings.LOG_DIR / "router.log", name="gitmanager.routers.system")

router = APIRouter(
    prefix="/api/system",
    tags=["system"],
    dependencies=[Depends(require_auth)],
)


@router.get("/tunnel", response_model=TunnelStatus)
async def api_get_tunnel_status():
    """Return the current Tailscale tunnel / funnel status."""
    return TunnelService().get_status()


@router.post("/tunnel/funnel", response_model=FunnelToggleResponse)
async def api_toggle_funnel(req: FunnelToggleRequest):
    """Enable or disable Tailscale funnel."""
    svc = TunnelService()
    ok, msg = svc.toggle(req.enable)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to toggle tunnel: {msg}",
        )
    return FunnelToggleResponse(status="ok", message=msg, tunnel=svc.get_status())


@router.get("/fs/browse", response_model=DirectoryBrowseResponse)
def api_browse_filesystem(path: str = Query(default="")):
    """Browse server filesystem directories for interactive folder selection."""
    return FilesystemService().browse(path)


@router.post("/fs/validate", response_model=PathValidationResult)
def api_validate_path(req: PathValidateRequest):
    """Validate a proposed project repository path."""
    return FilesystemService().validate(req.path)


