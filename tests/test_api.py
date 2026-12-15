from unittest.mock import Mock

import unittest
from unittest.mock import patch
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
        client, rag = self.client, self.rag
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/version").json() == {"version": "test"}
        assert "/ask" in client.get("/openapi.json").json()["paths"]
        rag.generate.assert_not_called()


    def test_ask(self):
        client, rag = self.client, self.rag
        response = client.post("/ask", json={"question": "  Что такое F1?  "})
        assert response.status_code == 200
        assert response.json() == {"answer": "Ответ", "version": "test",
                                   "request_id": response.headers["X-Request-ID"]}
        rag.generate.assert_called_once_with("Что такое F1?")


    def test_invalid(self):
        client, rag = self.client, self.rag
        for value in ["   ", 42, "", None, "a" * 2001]:
            with self.subTest(value=value):
                response = client.post("/ask", json={"question": value})
                assert response.status_code == 422
                assert response.json()["detail"]
                rag.generate.assert_not_called()


    def test_generation_error(self):
        client, rag = self.client, self.rag
        rag.generate.side_effect = RuntimeError("private data")
        response = client.post("/ask", json={"question": "Что такое F1?"})
        assert response.status_code == 500
        assert "private data" not in response.text
