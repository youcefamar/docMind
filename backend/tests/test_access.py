import secrets
import time

import pytest
from fastapi.testclient import TestClient
from main import app
from models.contracts import Principal
from routes import chat, documents, session, status
from services.accounts import AccountStore
from services.bm25_index import BM25IndexService
from services.dense_index import DenseIndexService
from services.ingestion import DocumentIngestionService
from services.quality_retriever import QualityRetriever
from tests.test_dense_index import KeywordEmbedder, add_document

client = TestClient(app)


@pytest.fixture()
def store(tmp_path, monkeypatch):
    accounts = AccountStore(tmp_path / "accounts.sqlite")
    monkeypatch.setattr(session, "accounts", accounts)
    service = DocumentIngestionService(tmp_path / "catalog")
    monkeypatch.setattr(documents, "ingestion_service", service)
    monkeypatch.setattr(documents, "dense_index", None)
    monkeypatch.setattr(status, "metadata_store", service.metadata_store)
    return service


def login(name, *categories, admin=False):
    password = secrets.token_urlsafe()
    session.accounts.save(Principal(username=name, admin=admin, categories=categories), password)
    response = client.post("/api/session", json={"username": name, "password": password})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_authentication_and_revocation(store, monkeypatch):
    assert client.get("/health").is_success
    invalid = "sensitive" * 40
    result = client.post("/api/session", json={"username": "demo", "password": invalid})
    assert result.status_code == 422
    assert invalid not in result.text
    assert (
        client.post("/api/session", json={"username": "demo", "password": "guess"}).status_code
        == 401
    )
    assert client.get("/api/docs", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.get("/api/runtime/status").status_code == 401
    assert client.post("/api/ask", json={"question": "x"}).status_code == 401
    assert client.post("/api/upload", content=b"bad").status_code == 401
    assert (
        "access-control-allow-origin"
        not in client.get("/health", headers={"Origin": "https://other.invalid"}).headers
    )
    auth = login("owner", admin=True)
    assert client.get("/api/session", headers=auth).json()["admin"]
    assert client.delete("/api/session", headers=auth).status_code == 204
    assert client.get("/api/session", headers=auth).status_code == 401
    auth = login("owner", admin=True)
    session.accounts.remove("owner")
    assert client.get("/api/session", headers=auth).status_code == 401
    auth = login("owner", admin=True)
    future = time.time() + 36000
    monkeypatch.setattr(time, "time", lambda: future)
    assert client.get("/api/session", headers=auth).status_code == 401


def test_reader_scope_before_ranking_and_generation(store, monkeypatch, tmp_path):
    catalog = store.metadata_store
    add_document(catalog, "a", "cats.md", "HR", "Cats are quiet.")
    add_document(catalog, "b", "private.md", "Finance", "Cats private payroll.")
    dense = DenseIndexService(tmp_path / "dense", KeywordEmbedder(), catalog)
    lexical = BM25IndexService(tmp_path / "bm", catalog)
    dense.rebuild_from_store()
    lexical.rebuild_from_store()
    monkeypatch.setattr(chat, "dense_index", dense)
    monkeypatch.setattr(chat, "quality_retriever", QualityRetriever(dense, lexical))

    def generate(*, sources, **kwargs):
        assert [s["filename"] for s in sources] == ["cats.md"]
        return "Cats are quiet. [S1]", 0.9, "High"

    monkeypatch.setattr(chat.llm_service, "generate_answer", generate)
    hr = login("reader", "HR")
    finance = login("finance", "Finance")
    for headers, name in [(hr, "cats.md"), (finance, "private.md")]:
        assert [d["filename"] for d in client.get("/api/docs", headers=headers).json()] == [name]
        assert client.get("/api/runtime/status", headers=headers).json()["document_count"] == 1
    assert client.get("/api/config/", headers=hr).json()["categories"] == ["HR"]
    for profile in ["fast", "quality"]:
        body = {"question": "cats", "retrieval_profile": profile}
        answer = client.post("/api/ask", json=body, headers=hr)
        assert answer.status_code == 200 and "private" not in answer.text
        assert answer.json()["citations"][0]["doc_id"] == "a"
        assert (
            client.post("/api/ask", json={**body, "category": "Finance"}, headers=hr).status_code
            == 403
        )
    for method, path in [
        ("POST", "upload"),
        ("DELETE", "doc/b"),
        ("POST", "doc/b/reindex"),
        ("POST", "sources/sync"),
        ("GET", "sources/status"),
        ("GET", "models/"),
        ("POST", "models/select"),
        ("POST", "models/download"),
    ]:
        assert client.request(method, "/api/" + path, headers=hr, json={}).status_code == 403


def test_upload_rejects_oversize_bad_and_incomplete_forms(store):
    owner = login("owner", admin=True)
    store.max_file_size = 64
    batch = [("files", ("a.txt", b"a" * 33)), ("files", ("b.txt", b"b" * 32))]
    assert client.post("/api/upload", headers=owner, files=batch).status_code == 413
    for filename, data, code in [
        ("x.txt", b"x" * 65, 413),
        ("x.pdf", b"broken", 400),
        ("x.pdf", b"%PDF-not-readable", 400),
        ("x.txt", b"", 400),
    ]:
        response = client.post("/api/upload", headers=owner, files={"files": (filename, data)})
        assert response.status_code == code
    headers = {**owner, "Content-Type": "multipart/form-data; boundary=demo"}
    part = (
        b'--demo\r\nContent-Disposition: form-data; name="files"; filename="incomplete.txt"\r\n\r\n'
    )
    assert client.post("/api/upload", headers=headers, content=part + b"partial").status_code == 400
    assert (
        client.post("/api/upload", headers=headers, content=iter([part, b"a" * 100])).status_code
        == 413
    )
    assert not list(store.documents_root.rglob("*.*"))
    assert all(d.status.value == "failed" for d in store.metadata_store.list_documents())


def test_interrupted_write_cleans_temp_file(store, monkeypatch):
    def interrupt(stream, target, **kwargs):
        target.write(b"partial")
        raise OSError("write interrupted")

    monkeypatch.setattr("services.ingestion.shutil.copyfileobj", interrupt)
    response = client.post(
        "/api/upload",
        headers=login("owner", admin=True),
        files={"files": ("upload.txt", b"an example")},
    )
    assert response.status_code == 400
    assert not list(store.documents_root.rglob("*.*"))
