# LLM gateway and model router

What should an application do when an upstream model fails? This FastAPI gateway returns a completion only when the adapter supplies usable text. A missing API key, malformed response or timeout has its own failure path. Callers can use HTTP status codes without parsing an error out of generated text.

[Routing code](main.py) · [OpenAI adapter](providers/openai_provider.py) · [Offline HTTP tests](tests/test_provider_contract.py) · [Applied AI portfolio](https://github.com/r-aaron-graham/AI-ML-Portfolio)

## Try the local route

Use Python 3.12 in a virtual environment. From the repository root, start the server.

```sh
python -m pip install -c requirements.lock -r requirements-dev.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

In another terminal, send a request to the deterministic local adapter. It reverses the prompt without calling a model.

```sh
curl -i http://127.0.0.1:8000/generate -H 'Content-Type: application/json' -d '{"prompt":"abc","provider":"local"}'
```

Expect HTTP 200 and `{"provider":"local","completion":"[LOCAL RESPONSE] cba"}`. Visit [the local API docs](http://127.0.0.1:8000/docs) to try a blank prompt or an unknown provider.

## Routing and errors

An explicit provider takes precedence over `DEFAULT_PROVIDER`, which defaults to `local`. `GET /providers` lists registered adapters, including unconfigured ones. The gateway does not silently retry or send prompts to a second provider.

| Condition | HTTP response |
| --- | --- |
| Unknown provider | 404 |
| Blank prompt, more than 16,000 characters, or unexpected field | 422 |
| Unexpected adapter exception | 500 with a generic error |
| Failed upstream request, malformed JSON or empty completion | 502 |
| Missing remote configuration | 503 |
| Adapter timeout or 30-second gateway deadline | 504 |

To opt in to external inference, set both `OPENAI_API_KEY` and `OPENAI_MODEL` in the server environment. Choose a Chat Completions model that supports `max_tokens=100` and `temperature=0`. Requests selecting `openai` then send the prompt externally and may incur charges. Keep the service on loopback for local use. Shared access requires authentication, rate limits and a deliberate browser origin policy.

## Verify

```sh
python -m pytest -q
python -m pip check
docker build -t reviewer-smoke .
docker run --rm -p 127.0.0.1:8000:8000 reviewer-smoke
```

Stop the development server before starting the container. CI checks local generation and the missing-configuration response in Docker. The tests use an in-memory HTTP transport for the remote adapter. Live account access, model quality, cost and availability remain unmeasured.

To add a provider, implement [BaseProvider](providers/base.py) and register it in [the registry](providers/__init__.py). The container and CI use the Linux Python 3.12 constraints in `requirements.lock`. See [SECURITY.md](SECURITY.md) for private reporting.
