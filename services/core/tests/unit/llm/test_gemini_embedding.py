"""Exercise request serialization through Gemini's installed SDK."""

import asyncio
import json

import httpx
from google import genai
from google.genai import types

from bebshax.llm.providers.gemini import GeminiProvider


def test_gemini_embedding_2_sends_each_text_as_its_own_content():
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"embeddings": [{"values": [1.0]}, {"values": [2.0]}]})

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as transport:
            client = genai.Client(
                api_key="offline-test",
                http_options=types.HttpOptions(httpx_async_client=transport),
            )
            provider = GeminiProvider(_client=client)
            embedding = await provider.embed("gemini-embedding-2", ["first text", "second text"])
            assert embedding.vectors == [[1.0], [2.0]]

    asyncio.run(exercise())
    body, = requests
    assert [(item["content"]["parts"], item["outputDimensionality"]) for item in body["requests"]] == [
        ([{"text": "first text"}], 768),
        ([{"text": "second text"}], 768),
    ]
