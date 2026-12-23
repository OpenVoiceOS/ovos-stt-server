# Licensed under the Apache License, Version 2.0
"""A translation route answers in English or with an error."""
import io
import wave

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ovos_stt_http_server.routers.openai_whisper import make_openai_whisper_router
from ovos_stt_http_server.routers.whisper_cpp_server import make_whisper_cpp_server_router

ROUTES = [
    (make_openai_whisper_router, "/openai/v1/audio/translations", {"model": "whisper-1"}),
    (make_whisper_cpp_server_router, "/whisper-cpp/inference", {"translate": "true"}),
]


class Model:
    def __init__(self, text, lang):
        self.answer = text, lang

    def transcribe(self, audio, lang="auto"):
        return self.answer

    def process_audio(self, audio, lang="auto"):
        return self.answer[0]


class Translator:
    def __init__(self, answer):
        self.answer = answer

    def translate(self, text, target=None, source=None):
        assert (text, target, source) == ("bonjour", "en", "fr-FR")
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def _post(route, model, translator):
    make_router, url, form = route
    app = FastAPI()
    app.include_router(make_router(model, translator=translator))
    buf = io.BytesIO()
    with wave.open(buf, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 160)
    return TestClient(app).post(url, files={"file": ("a.wav", buf.getvalue())}, data=form)


@pytest.mark.parametrize("route", ROUTES, ids=["openai", "whisper.cpp"])
class TestTranslateOrFail:
    def test_translation(self, route):
        response = _post(route, Model("bonjour", "fr-FR"), Translator("hello"))
        assert response.status_code == 200
        assert response.json()["text"] == "hello"

    def test_no_translator(self, route):
        assert _post(route, Model("bonjour", "fr-FR"), None).status_code == 501

    @pytest.mark.parametrize("answer", [RuntimeError("offline"), None, ""])
    def test_translator_fails(self, route, answer):
        response = _post(route, Model("bonjour", "fr-FR"), Translator(answer))
        assert response.status_code == 502
        assert "bonjour" not in response.text

    @pytest.mark.parametrize("text, lang", [("hello", "en"), ("hello", "en-GB"), ("", "fr-FR")])
    def test_nothing_to_translate(self, route, text, lang):
        response = _post(route, Model(text, lang), None)
        assert response.status_code == 200
        assert response.json()["text"] == text
