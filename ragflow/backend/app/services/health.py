from app import __version__
from app.core.config import Settings
from app.models.health import HealthStatus


def get_health(settings: Settings) -> HealthStatus:
    """Liveness only. Dependency checks arrive with the services they check."""
    return HealthStatus(status="ok", service=settings.app_name, version=__version__)
