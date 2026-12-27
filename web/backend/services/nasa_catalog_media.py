"""
NASA Science Exoplanet Catalog Media Discovery Service.
Discovers official NASA planet images (artist's concepts) and NASA Eyes 3D
visualizations from https://science.nasa.gov/exoplanet-catalog/<slug>/.
Never fabricates images or 3D assets when unavailable.
"""

import logging
import os
import re
import threading
import time
from typing import Any, Dict, Optional
import requests

logger = logging.getLogger(__name__)

NASA_CATALOG_BASE = "https://science.nasa.gov/exoplanet-catalog"


def _sanitize_tls_env() -> None:
    for key in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "SSL_CERT_FILE"):
        val = os.environ.get(key)
        if val and not os.path.exists(val):
            del os.environ[key]


def _planet_slug(planet_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", planet_name.strip().lower()).strip("-")


class NasaCatalogMediaService:
    """Discovers and caches official NASA Exoplanet Catalog media metadata."""

    def __init__(self, timeout_s: float = 10.0, cache_ttl_seconds: int = 86400):
        self.timeout_s = timeout_s
        self.cache_ttl_seconds = cache_ttl_seconds
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    def get_planet_media(self, planet_name: str) -> Dict[str, Any]:
        cleaned = (planet_name or "").strip()
        if not cleaned:
            return self._unavailable(cleaned, "Empty planet name")

        cache_key = cleaned.lower()
        now_mono = time.monotonic()
        with self._lock:
            cached = self._cache.get(cache_key)
            if cached and (now_mono - cached["_cached_at"]) < self.cache_ttl_seconds:
                out = dict(cached["data"])
                out["cached"] = True
                return out

        slug = _planet_slug(cleaned)
        detail_url = f"{NASA_CATALOG_BASE}/{slug}/"
        _sanitize_tls_env()
        try:
            resp = requests.get(detail_url, timeout=self.timeout_s)
            if resp.status_code == 404:
                data = self._unavailable(cleaned, f"No NASA Science catalog page at {detail_url}")
            else:
                resp.raise_for_status()
                html = resp.text
                og_imgs = re.findall(r'property=["\']og:image["\']\s+content=["\']([^"\']+)["\']', html)
                if not og_imgs:
                    og_imgs = re.findall(r'content=["\']([^"\']+)["\']\s+property=["\']og:image["\']', html)
                eyes_links = re.findall(r"(https://eyes\.nasa\.gov/apps/exo/[^\s\"'<>]+)", html)

                image_url = og_imgs[0] if og_imgs else None
                three_d_url = eyes_links[0] if eyes_links else None

                if image_url and three_d_url:
                    availability = "full"
                elif image_url:
                    availability = "image_only"
                elif three_d_url:
                    availability = "three_d_only"
                else:
                    availability = "unavailable"

                data = {
                    "planetName": cleaned,
                    "imageUrl": image_url,
                    "imageSource": "NASA Science Exoplanet Catalog" if image_url else None,
                    "imageType": "Artist's Concept" if image_url else None,
                    "catalogDetailUrl": detail_url,
                    "threeDUrl": three_d_url,
                    "threeDEmbedUrl": three_d_url,
                    "threeDAssetUrl": None,
                    "mediaAvailability": availability,
                    "cached": False,
                }
        except Exception as exc:
            logger.warning("NASA Catalog media fetch failed for %s: %s", cleaned, exc)
            data = self._unavailable(cleaned, str(exc), detail_url=detail_url)

        with self._lock:
            self._cache[cache_key] = {"_cached_at": now_mono, "data": dict(data)}
        return data

    def _unavailable(
        self,
        planet_name: str,
        reason: str,
        detail_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        return {
            "planetName": planet_name,
            "imageUrl": None,
            "imageSource": None,
            "imageType": None,
            "catalogDetailUrl": detail_url,
            "threeDUrl": None,
            "threeDEmbedUrl": None,
            "threeDAssetUrl": None,
            "mediaAvailability": "unavailable",
            "reason": reason,
            "cached": False,
        }
