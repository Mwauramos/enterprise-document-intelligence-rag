from pathlib import Path

from streamlit.testing.v1 import AppTest

from rag.service import Service


def test_workspace_boots_without_corpus(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ROOT", str(tmp_path))
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=15).run()
    assert not app.exception
    assert app.title[0].value == "Research Workspace"
    assert app.chat_input[0].placeholder == "Ask about the indexed documents"


def test_workspace_retrieval(tmp_path, monkeypatch):
    Service(tmp_path).ingest(b"Mombasa basic drinking water in 2022 was 52 percent.", "mombasa.txt")
    monkeypatch.setenv("RAG_ROOT", str(tmp_path))
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=20).run()
    app.chat_input[0].set_value("What was basic drinking water in Mombasa in 2022?").run()
    assert not app.exception
    assert len(app.chat_message) == 2
    app.run()
    assert any("52 percent" in element.value for element in app.text)
