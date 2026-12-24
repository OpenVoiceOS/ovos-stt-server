# Licensed under the Apache License, Version 2.0
"""A translation route answers in English or with an error."""
import io
import wave

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import ovos_stt_http_server as srv
from ovos_stt_http_server.routers.openai_whisper import make_openai_whisper_router
from ovos_stt_http_server.routers.whisper_cpp_server import make_whisper_cpp_server_router

ROUTES = [
    (make_openai_whisper_router, "/openai/v1/audio/translations", {"model": "whisper-1"}),
    (make_whisper_cpp_server_router, "/whisper-cpp/inference", {"translate": "true"}),
]


class Model:
    def __init__(self, text, lang):
        self.answer = text, lang

    def transcribe_source(self, audio, lang="auto"):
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
        response = _post(route, Model("bonjour", "fr-FR"), None)
        assert response.status_code == 501
        assert response.json()["detail"].startswith("This server has no translate plugin.")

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


class Engine:
    """An STT plugin that hears French and cannot detect a language."""
    available_languages = {"en-US", "fr-FR"}

    def __init__(self, config=None):
        self.lang = "en-US"

    def execute(self, audio, language=None):
        return "bonjour"


class SourceTranslator:
    def translate(self, text, target=None, source=None):
        return f"{text} from {source}"


@pytest.fixture(params=[srv.ModelContainer, srv.MultiModelContainer])
def container(request, monkeypatch):
    monkeypatch.setattr(srv, "load_stt_plugin", lambda plugin: Engine)
    return request.param("fake", config={"lang": "en-US"})


@pytest.mark.parametrize("route", ROUTES, ids=["openai", "whisper.cpp"])
class TestAssumedLanguage:
    """The configured language says nothing about the speech."""

    def test_translation(self, route, container):
        response = _post(route, container, SourceTranslator())
        assert response.status_code == 200
        assert response.json()["text"] == "bonjour from None"

    def test_no_translator(self, route, container):
        """English speech needs no translator, so the answer says how to name it."""
        response = _post(route, container, None)
        assert response.status_code == 501
        detail = response.json()["detail"]
        assert "could not find the language of the speech" in detail
        assert "'language' field" in detail
        assert "language detection plugin" in detail

    def test_detected_language(self, route, container, monkeypatch):
        monkeypatch.setattr(container, "detect_language", lambda *args: ("fr-FR", 0.9))
        response = _post(route, container, SourceTranslator())
        assert response.json()["text"] == "bonjour from fr-FR"

    def test_detected_english(self, route, container, monkeypatch):
        monkeypatch.setattr(container, "detect_language", lambda *args: ("en-US", 0.9))
        assert _post(route, container, None).json()["text"] == "bonjour"

    def test_language_of_an_audio_transformer(self, route, container, monkeypatch):
        monkeypatch.setattr(container, "transform_audio",
                            lambda audio: (audio, {"stt_lang": "fr-FR"}))
        response = _post(route, container, SourceTranslator())
        assert response.json()["text"] == "bonjour from fr-FR"


def test_the_language_that_the_client_names(container):
    make_router, url, form = ROUTES[1]
    response = _post((make_router, url, {**form, "language": "en"}), container, None)
    assert response.json()["text"] == "bonjour"
