import math

DEFAULT_RADIUS_M = 200


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def check_geofence(location, template_settings: dict, lat: float | None, lng: float | None, accuracy: float | None):
    """Returns (distance_m, within, exception_reason). within is None when it cannot be checked."""
    if not template_settings.get("geofence_enabled", True):
        return None, None, None
    if location.latitude is None or location.longitude is None:
        return None, None, None
    if lat is None or lng is None:
        return None, False, "GPS location unavailable on the device"
    radius = location.geofence_radius_m or template_settings.get("geofence_radius_m") or DEFAULT_RADIUS_M
    dist = haversine_m(lat, lng, location.latitude, location.longitude)
    # Give the auditor the benefit of poor GPS accuracy, capped so a 5 km fix can't pass.
    tolerance = min(accuracy or 0, 100)
    if dist <= radius + tolerance:
        return round(dist, 1), True, None
    return round(dist, 1), False, f"Auditor was {dist:.0f} m from the location (allowed {radius} m)"
