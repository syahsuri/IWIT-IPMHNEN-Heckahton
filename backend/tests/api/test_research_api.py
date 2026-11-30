def add_source(client, **fields):
    payload = {"name": "Komdigi advisories", "url": "https://www.komdigi.go.id/", "source_type": "Government Advisory", **fields}
    return client.post("/api/research/sources", json=payload)


def test_source_crud(client):
    created = add_source(client)
    assert created.status_code == 201
    source = created.json()
    assert source["id"] == "SRC-000001"
    assert client.get("/api/research/sources").json()[0]["name"] == "Komdigi advisories"
    updated = client.patch(f"/api/research/sources/{source['id']}", json={"notes": "Check weekly", "active": False})
    assert updated.status_code == 200
    assert updated.json()["active"] is False
    assert client.delete(f"/api/research/sources/{source['id']}").status_code == 204
    assert client.get("/api/research/sources").json() == []


def test_filter_sources(client):
    add_source(client)
    add_source(client, name="Tempo", url="https://tempo.co", source_type="News Publication")
    news = client.get("/api/research/sources", params={"source_type": "News Publication"}).json()
    assert [s["name"] for s in news] == ["Tempo"]
    search = client.get("/api/research/sources", params={"search": "komdigi"}).json()
    assert [s["name"] for s in search] == ["Komdigi advisories"]


def test_invalid_source_type_is_rejected(client):
    assert add_source(client, source_type="Dark Web Forum").status_code == 422
