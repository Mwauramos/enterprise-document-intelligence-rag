from fastapi.testclient import TestClient

from rag.api import create_app
from rag.service import Service


def test_api_end_to_end(tmp_path, monkeypatch):
    service = Service(tmp_path)
    client = TestClient(create_app(service))
    assert client.get("/health").json()["documents"] == 0
    data = b"Sample county has basic water access for 52 percent of households."
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post("/documents?filename=sample.txt", content=data, headers=headers).status_code == 403
    monkeypatch.setenv("RAG_ADMIN_TOKEN", "fixture-write-token")
    headers["Authorization"] = "Bearer fixture-write-token"
    assert client.post("/documents?filename=../sample.txt", content=data, headers=headers).status_code == 400
    assert client.post("/documents?filename=sample.pdf", content=data, headers=headers).status_code == 422
    registration = client.post("/documents?filename=sample.txt", content=data, headers=headers)
    assert registration.status_code == 201
    row = registration.json()
    query = {"question": "What is the basic water access for Sample county?", "mode": "lexical"}
    assert client.post("/search", json={**query, "k": 60}).status_code == 422
    assert client.post("/answer", json={**query, "provider": True}).status_code == 403
    response = client.post("/answer", json=query)
    assert response.status_code == 200
    claim = response.json()["answer"]["claims"][0]
    chunk = client.get("/sources/" + claim["chunk_id"]).json()
    assert claim["quote"] in chunk["text"]
    target = "/documents/" + row["id"] + "/" + row["version"]
    assert client.post(target + "/reindex", headers={"Authorization": headers["Authorization"]}, json={"size": 80, "overlap": 10}).status_code == 200
    assert client.delete(target, headers=headers).json() == {"deleted": True}
    assert client.get("/health").json()["documents"] == 0
    assert client.post("/search", json=query).json()["hits"] == []
    assert all("question" not in row and "quote" not in row for row in client.get("/monitor").json())
    monkeypatch.setenv("RAG_READ_TOKEN", "fixture-read-token")
    assert client.get("/documents").status_code == 401
    assert client.get("/documents", headers={"X-RAG-Read-Token": "fixture-read-token"}).status_code == 200


def test_demo_disables_upload_even_with_admin_token(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_DEMO", "1")
    monkeypatch.setenv("RAG_ADMIN_TOKEN", "fixture-admin")
    client = TestClient(create_app(Service(tmp_path)))
    assert client.post("/documents?filename=sample.txt", content=b"fixture",
                       headers={"Authorization": "Bearer fixture-admin", "Content-Type": "application/octet-stream"}).status_code == 403
