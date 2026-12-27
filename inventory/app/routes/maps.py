"""Map tile wizard routes (regions and tile size estimates)."""
from __future__ import annotations

from flask import Blueprint, jsonify, request

from map_ops import wizard_estimate, wizard_list_regions

bp = Blueprint("maps", __name__)


@bp.route("/api/map/regions")
def api_map_regions():
    """List all map regions (continents, countries, states) and map sources."""
    try:
        return jsonify(wizard_list_regions())
    except Exception as e:
        return jsonify({"error": str(e), "regions": [], "grouped": {}, "map_sources": []}), 500


@bp.route("/api/map/estimate")
def api_map_estimate():
    """Estimate tile count and size for a region and zoom range."""
    try:
        region = (request.args.get("region") or "").strip()
        min_zoom = int(request.args.get("min_zoom") or 8)
        max_zoom = int(request.args.get("max_zoom") or 12)
        if not region:
            return jsonify({"error": "region required"}), 400
        result = wizard_estimate(region, min_zoom=min_zoom, max_zoom=max_zoom)
        if result is None:
            return jsonify({"error": f"Unknown region: {region}"}), 404
        return jsonify(result)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500
