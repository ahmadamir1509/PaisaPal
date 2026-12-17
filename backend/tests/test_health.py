def test_health_returns_ok_with_database(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "PaisaPal API"
    assert isinstance(body["gemini_configured"], bool)
    assert body["database"]["connected"] is True
    assert body["database"]["schema_version"] == 2
    assert body["database"]["tables"] == body["database"]["expected_tables"] == 10
    assert body["database"]["missing_tables"] == []


def test_health_never_leaks_api_key(client):
    text = client.get("/api/health").text.lower()
    assert "api_key" not in text


def test_cors_allows_frontend_origin(client):
    response = client.options(
        "/api/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cors_blocks_unknown_origin(client):
    response = client.options(
        "/api/health",
        headers={"Origin": "http://evil.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers.get("access-control-allow-origin") is None
