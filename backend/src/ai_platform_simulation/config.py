"""Settings for the server, read once from the environment and backend/.env.

Paths default to this repository's layout, with ai-platform checked out next to it:

    infra/
      ai-platform/             Terraform; grant_access.py lives in its identity stack
      ai-platform-simulation/  this repository (backend/, frontend/)
"""

import importlib.util
import os
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent
ENV_FILE = BACKEND_DIR / ".env"

load_dotenv(ENV_FILE, override=True)


@dataclass(frozen=True)
class Settings:
    env: str
    infra_dir: Path
    ui_dist_dir: Path
    # Where a guest lands after accepting the invitation.
    invite_redirect: str
    ui_redirect_uri: str
    # The audit hubs (ai-platform data stack); the Audit tab says what to set when these are missing.
    audit_namespace: str
    audit_hubs: list[str]
    # The zone's Log Analytics workspace ID (a GUID); the Usage tab says what to set when it is missing.
    log_analytics_workspace_id: str


def load_settings() -> Settings:
    return Settings(
        env=os.environ.get("AIPLAT_ENV", "dev"),
        infra_dir=Path(os.environ.get("AIPLAT_INFRA_DIR", REPO_DIR.parent / "ai-platform" / "infra")),
        ui_dist_dir=Path(os.environ.get("UI_DIST_DIR", REPO_DIR / "frontend" / "dist")),
        invite_redirect=os.environ.get("INVITE_REDIRECT_URL", "https://myapps.microsoft.com"),
        ui_redirect_uri=os.environ.get("UI_REDIRECT_URI", "http://localhost:8500/auth/callback"),
        audit_namespace=os.environ.get("AUDIT_EVENTHUB_NAMESPACE", ""),
        audit_hubs=[hub.strip() for hub in os.environ.get("AUDIT_HUBS", "").split(",") if hub.strip()],
        log_analytics_workspace_id=os.environ.get("LOG_ANALYTICS_WORKSPACE_ID", ""),
    )


def load_grant_access(infra_dir: Path) -> ModuleType:
    """grant_access.py from the ai-platform identity stack: reads its outputs and changes group membership."""
    path = infra_dir / "stacks" / "env" / "identity" / "grant_access.py"
    spec = importlib.util.spec_from_file_location("grant_access", path)
    if spec is None or spec.loader is None or not path.is_file():
        raise RuntimeError(f"No grant_access.py at {path}; check out ai-platform next to this repo or set AIPLAT_INFRA_DIR")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
