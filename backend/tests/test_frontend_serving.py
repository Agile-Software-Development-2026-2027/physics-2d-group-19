from fastapi.testclient import TestClient

import app.main as main_module


def test_backend_serves_frontend_and_client_routes(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<main>frontend</main>", encoding="utf-8")
    monkeypatch.setattr(main_module, "FRONTEND_DIST", tmp_path)

    with TestClient(main_module.create_app()) as client:
        assert client.get("/").text == "<main>frontend</main>"
        assert client.get("/processing").text == "<main>frontend</main>"


def test_backend_does_not_return_frontend_for_missing_asset(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<main>frontend</main>", encoding="utf-8")
    monkeypatch.setattr(main_module, "FRONTEND_DIST", tmp_path)

    with TestClient(main_module.create_app()) as client:
        assert client.get("/assets/missing.js").status_code == 404


def test_unknown_api_route_stays_not_found(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<main>frontend</main>", encoding="utf-8")
    monkeypatch.setattr(main_module, "FRONTEND_DIST", tmp_path)

    with TestClient(main_module.create_app()) as client:
        response = client.get("/api/unknown")
        assert response.status_code == 404
