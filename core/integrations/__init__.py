"""core/integrations package
Third-party ecosystem connectors: Spotify, Obsidian, Games, LaTeX, Email, Biometrics, Sandboxes, and Star Office.
"""
from core.integrations.spotify_bridge import SpotifyBridge
from core.integrations.obsidian_connector import ObsidianConnector
from core.integrations.game_bridge import GameBridge
from core.integrations.latex_engine import LatexEngine
from core.integrations.email_engine import EmailEngine
from core.integrations.biometrics import biometrics
from core.integrations.sandbox_bridge import SandboxBridge
from core.integrations.star_office import sync_star_office, STAR_OFFICE_URL
from core.integrations.deepcrawl_client import DeepcrawlClient, deepcrawl_client

__all__ = [
    "SpotifyBridge",
    "ObsidianConnector",
    "GameBridge",
    "LatexEngine",
    "EmailEngine",
    "biometrics",
    "SandboxBridge",
    "sync_star_office",
    "STAR_OFFICE_URL",
    "DeepcrawlClient",
    "deepcrawl_client",
]
