"""Unit & endpoint tests for NASA Science Exoplanet Catalog Media Discovery."""

from app import app, nasa_media_service
from services.nasa_catalog_media import NasaCatalogMediaService


def test_nasa_media_discovery_full_and_unavailable(monkeypatch):
    svc = NasaCatalogMediaService()

    class FakeResp:
        def __init__(self, status_code, text):
            self.status_code = status_code
            self.text = text

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

    def fake_get(url, timeout=10):
        if "tres-2-b" in url:
            return FakeResp(
                200,
                '<meta property="og:image" content="https://assets.science.nasa.gov/tres2b.jpg">'
                '<a href="https://eyes.nasa.gov/apps/exo/#/planet/TrES-2_b">3D</a>',
            )
        if "image-only-b" in url:
            return FakeResp(200, '<meta property="og:image" content="https://assets.science.nasa.gov/imgonly.jpg">')
        return FakeResp(404, "Not found")

    monkeypatch.setattr("services.nasa_catalog_media.requests.get", fake_get)

    full = svc.get_planet_media("TrES-2 b")
    assert full["mediaAvailability"] == "full"
    assert full["imageUrl"] == "https://assets.science.nasa.gov/tres2b.jpg"
    assert full["threeDUrl"] == "https://eyes.nasa.gov/apps/exo/#/planet/TrES-2_b"
    assert full["imageType"] == "Artist's Concept"

    # Cache hit
    assert svc.get_planet_media("TrES-2 b")["cached"] is True

    img_only = svc.get_planet_media("Image Only b")
    assert img_only["mediaAvailability"] == "image_only"
    assert img_only["threeDUrl"] is None

    unavail = svc.get_planet_media("Unknown Planet b")
    assert unavail["mediaAvailability"] == "unavailable"
    assert unavail["imageUrl"] is None


def test_catalog_media_endpoint(monkeypatch):
    monkeypatch.setattr(
        nasa_media_service,
        "get_planet_media",
        lambda name: {
            "planetName": name,
            "imageUrl": "https://assets.science.nasa.gov/kepler8b.jpg",
            "imageSource": "NASA Science Exoplanet Catalog",
            "imageType": "Artist's Concept",
            "catalogDetailUrl": "https://science.nasa.gov/exoplanet-catalog/kepler-8-b/",
            "threeDUrl": "https://eyes.nasa.gov/apps/exo/#/planet/Kepler-8_b",
            "threeDEmbedUrl": "https://eyes.nasa.gov/apps/exo/#/planet/Kepler-8_b",
            "threeDAssetUrl": None,
            "mediaAvailability": "full",
        },
    )
    app.config["TESTING"] = True
    with app.test_client() as c:
        r = c.get("/api/catalog/media/Kepler-8%20b")
        assert r.status_code == 200
        data = r.get_json()
        assert data["media"]["planetName"] == "Kepler-8 b"
        assert data["media"]["mediaAvailability"] == "full"
