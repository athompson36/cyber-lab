"""Flask Blueprint registry for the Cyber-Lab web application."""
from __future__ import annotations


def register_blueprints(app) -> None:
    """Register all domain Blueprints on the given Flask app."""
    from routes.api_v1 import bp as api_v1_bp
    from routes.config_wizard import bp as config_wizard_bp
    from routes.debug import bp as debug_bp
    from routes.devices import bp as devices_bp
    from routes.docker import bp as docker_bp
    from routes.edu import bp as edu_bp
    from routes.flash import bp as flash_bp
    from routes.fleet import bp as fleet_bp
    from routes.inventory import bp as inventory_bp
    from routes.maps import bp as maps_bp
    from routes.ota import bp as ota_bp
    from routes.projection import bp as projection_bp
    from routes.projects import bp as projects_bp
    from routes.settings import bp as settings_bp
    from routes.voice import bp as voice_bp
    from routes.workspace import bp as workspace_bp

    for bp in (
        inventory_bp,
        settings_bp,
        docker_bp,
        workspace_bp,
        devices_bp,
        config_wizard_bp,
        maps_bp,
        debug_bp,
        flash_bp,
        fleet_bp,
        ota_bp,
        voice_bp,
        projection_bp,
        edu_bp,
        api_v1_bp,
        projects_bp,
    ):
        app.register_blueprint(bp)
