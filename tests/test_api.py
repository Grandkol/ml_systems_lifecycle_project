import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.api import create_app


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.rag = Mock()
        self.rag.generate.return_value = {"answer": "Ответ"}
        with patch.dict("os.environ", RAG_VERSION="test", MAX_QUESTION_LENGTH="2000"):
            self.client = TestClient(create_app(self.rag))
        self.addCleanup(self.client.close)

    def test_info(self):
        assert self.client.get("/health").json() == {"status": "ok"}
        assert self.client.get("/version").json() == {"version": "test"}
        assert "/ask" in self.client.get("/openapi.json").json()["paths"]
        self.rag.generate.assert_not_called()

    def test_ask(self):
        response = self.client.post("/ask", json={"question": "  Что такое F1?  "})
        assert response.status_code == 200
        assert response.json() == {
            "answer": "Ответ",
            "version": "test",
            "request_id": response.headers["X-Request-ID"],
        }
        self.rag.generate.assert_called_once_with("Что такое F1?")

    def test_invalid(self):
        for value in ["   ", 42, "", None, "a" * 2001]:
            with self.subTest(value=value):
                response = self.client.post("/ask", json={"question": value})
                assert response.status_code == 422
                assert response.json()["detail"]
                self.rag.generate.assert_not_called()

    def test_generation_error(self):
        self.rag.generate.side_effect = RuntimeError("private data")
        response = self.client.post("/ask", json={"question": "Что такое F1?"})
        assert response.status_code == 500
        assert "private data" not in response.text
