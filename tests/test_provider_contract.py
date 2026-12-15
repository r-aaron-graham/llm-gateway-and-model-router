"""Exercise FastAPI and the real adapter through an in-memory HTTP transport."""

import json
from unittest import TestCase
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from main import app


class ProviderContractTests(TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))
        self.enterContext(patch.dict("os.environ", {
            "OPENAI_API_KEY": "fixture-only",
            "OPENAI_MODEL": "fixture-model",
            "DEFAULT_PROVIDER": "local",
        }))

    def invoke(self, handler):
        transport = httpx.MockTransport(handler)
        fake = httpx.AsyncClient(transport=transport)
        with patch("providers.openai_provider.httpx.AsyncClient", return_value=fake):
            return self.client.post("/generate", json={"provider": "openai", "prompt": "sample"})

    def test_valid_upstream_response(self):
        def reply(request):
            self.assertEqual(request.headers["Authorization"], "Bearer fixture-only")
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "fixture-model")
            self.assertEqual(payload["messages"][-1]["content"], "sample")
            self.assertEqual(payload["max_tokens"], 100)
            return httpx.Response(200, json={"choices": [{"message": {"content": " hello "}}]})

        result = self.invoke(reply)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json(), {"provider": "openai", "completion": "hello"})

    def test_configuration_error_stops_before_network(self):
        for key in ("OPENAI_API_KEY", "OPENAI_MODEL"):
            with self.subTest(key=key), patch.dict("os.environ", {key: " "}):
                with patch("providers.openai_provider.httpx.AsyncClient") as client:
                    result = self.client.post("/generate", json={"provider": "openai", "prompt": "hi"})
                    self.assertEqual(result.status_code, 503)
                    client.assert_not_called()

    def test_upstream_errors_are_never_completions(self):
        for response in (
            httpx.Response(429, text="private error"),
            httpx.Response(200, text="invalid json"),
            httpx.Response(200, json={"choices": []}),
            httpx.Response(200, json={"choices": [{"message": {"content": None}}]}),
            httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]}),
        ):
            with self.subTest(response=response):
                result = self.invoke(lambda request: response)
                self.assertEqual(result.status_code, 502)
                self.assertEqual(result.json(), {"detail": "Provider request failed"})

    def test_timeout(self):
        def timeout(request):
            raise httpx.ReadTimeout("private diagnostic", request=request)

        result = self.invoke(timeout)
        self.assertEqual(result.status_code, 504)
        self.assertEqual(result.json(), {"detail": "Provider timed out"})

    def test_adapter_exception_is_redacted(self):
        with patch("main.get_provider") as provider:
            provider.return_value.generate = AsyncMock(side_effect=RuntimeError("private error"))
            response = self.client.post("/generate", json={"prompt": "hi"})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Internal provider error"})

    def test_invalid_inputs_stop_before_routing(self):
        with patch("main.get_provider") as provider:
            for body in ({"prompt": "  "}, {"prompt": "x" * 16001},
                         {"prompt": "hi", "provider": ""}, {"prompt": "hi", "model": "test"}):
                self.assertEqual(self.client.post("/generate", json=body).status_code, 422)
            provider.assert_not_called()

    def test_explicit_local_provider_overrides_default(self):
        with patch.dict("os.environ", {"DEFAULT_PROVIDER": "unknown"}):
            self.assertEqual(self.client.post("/generate", json={"prompt": "ok"}).status_code, 404)
            body = {"prompt": "ok", "provider": "local"}
            self.assertEqual(self.client.post("/generate", json=body).status_code, 200)
