# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
import base64
import binascii
import wave
from typing import List, Tuple, Optional, Set, Union
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from ovos_config import Configuration
from ovos_plugin_manager.audio_transformers import load_audio_transformer_plugin, AudioLanguageDetector
from ovos_plugin_manager.stt import load_stt_plugin
from ovos_plugin_manager.transformer_services import (AudioTransformersService,
                                                      UtteranceTransformersService)
from ovos_plugin_manager.utils.audio import AudioFile, AudioData
from ovos_spec_tools import lang_matches
from ovos_utils.log import LOG
from pydantic import BaseModel, Field
from starlette.requests import Request

from ovos_stt_http_server.audio_utils import MAX_SAMPLE_RATE, to_audio_data


def _load_translator():
    """Load the configured OVOS translate plugin for /audio/translations.

    OpenAI's translations endpoint always returns English, so we run an extra
    translate step after ASR. Returns the translator, or ``None`` if no plugin
    is configured/available (the endpoint then returns the untranslated text).
    """
    try:
        from ovos_plugin_manager.language import OVOSLangTranslationFactory
        return OVOSLangTranslationFactory.create()
    except Exception as exc:
        LOG.debug(f"no translate plugin available for /audio/translations: {exc}")
        return None


class TransformerPipelines:
    """Transformer pipelines shared by the model containers.

    Loading is config-gated and opt-in via the mycroft.conf
    ``audio_transformers`` / ``utterance_transformers`` sections; with no
    config both chains are empty and audio/transcripts pass through
    untouched.
    """

    def init_transformers(self):
        self.audio_transformers = AudioTransformersService(
            config=Configuration().get("audio_transformers") or {})
        self.utterance_transformers = UtteranceTransformersService(
            config=Configuration().get("utterance_transformers") or {})

    def transform_audio(self, audio: AudioData) -> Tuple[AudioData, dict]:
        """Run the audio transformer chain before the STT stage.

        Returns the (possibly modified) audio and the chain's context —
        e.g. ``stt_lang`` when an AudioLanguageDetector is in the chain.
        """
        if not self.audio_transformers.plugins:
            return audio, {}
        chunk, context = self.audio_transformers.transform(audio.frame_data)
        audio = AudioData(chunk, audio.sample_rate, audio.sample_width)
        return audio, context

    def transform_utterance(self, utterance: str, lang: str) -> str:
        """Run the utterance transformer chain on a transcript."""
        if not utterance or not self.utterance_transformers.plugins:
            return utterance
        utterances, _ = self.utterance_transformers.transform(
            [utterance], {"lang": lang})
        return utterances[0] if utterances else utterance


class ModelContainer(TransformerPipelines):
    def __init__(self, plugin: str, lang_plugin: str = None, config: dict = None):
        self.init_transformers()
        if config is None:
            # match OVOSSTTFactory behaviour: pick up the plugin's section from
            # mycroft.conf so a mounted config file can select model/voice/etc.
            config = Configuration().get("stt", {}).get(plugin) or {}
        plugin = load_stt_plugin(plugin)
        self.lang_plugin = None
        if not plugin:
            raise ValueError(f"Failed to load STT: {plugin}")
        if lang_plugin:
            lang_plugin = load_audio_transformer_plugin(lang_plugin)
            if not lang_plugin:
                raise ValueError(f"Failed to load lang detection plugin: {lang_plugin}")
            assert issubclass(lang_plugin, AudioLanguageDetector)
            LOG.info(f"Loading Audio Language detector plugin: {lang_plugin}")
            self.lang_plugin = lang_plugin()
        LOG.info(f"Loading STT plugin: {plugin}")
        self.engine = plugin(config)
        if self.lang_plugin:
            self.engine.bind(self.lang_plugin)

    def detect_language(self, audio, valid_langs: Optional[Union[Set[str], List[str]]] = None) -> Tuple[str, float]:
        """Detect the spoken language.

        Prefers the dedicated lang plugin when one is bound, else the plugin's
        own detect_language. Raises NotImplementedError in a shape the caller
        can turn into HTTP 501 when neither path exists; a plugin that inherits
        the OPM stub without overriding it counts as not supported.
        """
        if self.lang_plugin is not None:
            return self.lang_plugin.detect(audio, valid_langs)
        if not hasattr(self.engine, "detect_language"):
            raise NotImplementedError(f"{type(self.engine).__name__} does not support audio language detection")
        if isinstance(audio, bytes):
            # an engine detects from AudioData, a detector plugin from bytes
            audio = AudioData(audio, 16000, 2)
        # the OPM STT template stubs detect_language; an engine that did not
        # override it cannot detect anything, so accept the plugin's own
        # NotImplementedError wording as its answer rather than probing fakes
        try:
            return self.engine.detect_language(audio, valid_langs)
        except NotImplementedError:
            raise NotImplementedError(f"{type(self.engine).__name__} does not support audio language detection") from None

    def transcribe(self, audio: AudioData, lang: str = "auto") -> Tuple[str, str]:
        """Transcribe audio and report the language the transcription used.

        `process_audio` returns the utterance alone, so a caller that passed
        "auto" could not tell which language the engine answered in. A router
        that reports the language, or translates from it, needs that answer.

        Args:
            audio: the audio to transcribe.
            lang: a language code, or "auto" (or empty) to resolve one.

        Returns:
            The utterance, and the language code the engine transcribed in.
            The language is never "auto".
        """
        lang = lang or "auto"
        _reject_invalid_audio(audio)
        audio, context = self.transform_audio(audio)
        if lang == "auto" and context.get("stt_lang"):
            lang = context["stt_lang"]
        if lang == "auto":
            try:
                lang, _ = self.detect_language(audio, self.engine.available_languages)
            except Exception as e:
                LOG.debug(f"language detection failed, falling back to configured lang: {e}")
                lang = self.engine.lang
        if lang == "auto":
            # a detector that answers "auto" resolved nothing
            lang = self.engine.lang
        lang = _reject_unresolved_lang(lang)
        try:
            utterance = self.engine.execute(audio, language=lang) or ""
        except ValueError:
            _reject_unsupported_lang(lang, self.engine.available_languages)
            raise
        return self.transform_utterance(utterance, lang), lang

    def process_audio(self, audio: AudioData, lang: str = "auto"):
        return self.transcribe(audio, lang)[0]


class UnresolvedLanguage(ValueError):
    """No language could be resolved for a request.

    A dedicated class, because the handler that answers 400 must not catch
    every ValueError. A plugin that raises ValueError for a fault of its own,
    and a bad query parameter, are not bad-language requests: they must keep
    answering 500 rather than telling the caller its request was wrong and
    leaking an internal message.
    """


class InvalidInput(ValueError):
    """The request carries audio or a language the engine cannot use.

    A dedicated class for the same reason as :class:`UnresolvedLanguage`: the
    handler that answers 400 must not catch every ValueError, so a plugin that
    fails on its own account keeps answering 500.
    """


# `lang_distance` scores a different language 80 or more and a different script
# of one language (zh-TW against zh) 54 to 64, so 79 separates the two. The
# default of 10 refuses zh-TW for an engine that lists zh, which engines accept.
_SAME_LANGUAGE_MAX_DISTANCE = 79


def _reject_unsupported_lang(lang: str, supported) -> None:
    """Raise when the engine advertises languages and none is this one's language.

    Called only after the engine refused the language: the advertised list is
    not complete for every plugin, so a language the engine serves is never
    checked. An engine that advertises no list is not checked. A plugin class
    with an instance property gives no list.
    """
    if isinstance(supported, (set, frozenset, list, tuple)) and supported and not any(lang_matches(lang, tag, max_distance=_SAME_LANGUAGE_MAX_DISTANCE)
                             for tag in supported):
        raise InvalidInput(f"the language '{lang}' is not one this STT engine supports.")


def _reject_invalid_audio(audio: AudioData) -> None:
    """Raise when the audio ends inside a sample.

    PCM is a whole number of samples. A body cut inside one decodes in no
    engine: numpy answers `buffer size must be a multiple of element size`.
    """
    width = audio.sample_width
    if len(audio.frame_data) % width:
        raise InvalidInput(
            f"the audio is {len(audio.frame_data)} bytes, which is not a whole "
            f"number of {width}-byte samples. Send complete samples.")


def _reject_unresolved_lang(lang: Optional[str]) -> str:
    """Return a concrete language code, or raise.

    An STT plugin reads the language as a vocabulary token. The onnx-asr
    plugin builds `<|auto|>`, which the NeMo vocabulary does not hold, and
    answers `KeyError: '<|auto|>'`. So an unresolved language must stop here,
    with a message that names the cause, and never reach an engine.
    """
    if lang and lang != "auto":
        return lang
    raise UnresolvedLanguage(
        "no language was resolved for this audio: language detection is not "
        "available or answered 'auto', and no language is configured. Send an "
        "explicit language, or configure one for the plugin.")


class MultiModelContainer(TransformerPipelines):
    """ loads 1 model per language """

    def __init__(self, plugin: str, lang_plugin: str = None, config: dict = None):
        # transformer chains are shared across the per-language engines
        self.init_transformers()
        if config is None:
            config = Configuration().get("stt", {}).get(plugin) or {}
        self.plugin_class = load_stt_plugin(plugin)
        self.lang_plugin = None
        if not self.plugin_class:
            raise ValueError(f"Failed to load STT: {plugin}")
        if lang_plugin:
            lang_plugin = load_audio_transformer_plugin(lang_plugin)
            if not lang_plugin:
                raise ValueError(f"Failed to load lang detection plugin: {lang_plugin}")
            assert issubclass(lang_plugin, AudioLanguageDetector)
            self.lang_plugin = lang_plugin()
        self.engines = {}
        self.config = config or {}

    def _configured_lang(self) -> str:
        # the plugin section of a --multi server usually holds no language,
        # so the global one is the fallback, as OPM does for a single engine.
        # Lower case, as /stt sends it: engines are keyed by the exact string.
        return (self.config.get("lang") or Configuration().get("lang") or "auto").lower()

    def detect_language(self, audio, valid_langs: Optional[Union[Set[str], List[str]]] = None) -> Tuple[str, float]:
        if self.lang_plugin is None:
            raise NotImplementedError(f"{self.plugin_class.__name__} does not support audio language detection")
        return self.lang_plugin.detect(audio, valid_langs)

    def get_engine(self, lang: str):
        if lang not in self.engines:
            self.load_engine(lang)
        return self.engines[lang]

    def load_engine(self, lang: str, config=None):
        # might need to load multiple models per language
        # a copy per engine: the shared config keeps the configured language
        config = dict(config or self.config)
        config["lang"] = lang
        self.engines[lang] = self.plugin_class(config=config)
        if self.lang_plugin:
            self.engines[lang].bind(self.lang_plugin)

    def unload_engine(self, lang: str):
        if lang in self.engines:
            self.engines.pop(lang)

    def process_audio(self, audio: AudioData, lang: str):
        """
        Transcribes the provided audio using the engine for the specified language.
        
        Parameters:
            audio (AudioData): Audio content to transcribe.
            lang (str): Language code identifying which engine to use.
        
        Returns:
            str: Transcribed text for the audio, or an empty string if no transcription is produced.
        """
        return self.transcribe(audio, lang)[0]

    def transcribe(self, audio: AudioData, lang: str) -> Tuple[str, str]:
        """Transcribe audio and report the language the transcription used.

        Args:
            audio: the audio to transcribe.
            lang: a language code, or "auto" (or empty) to resolve one: from
                the audio transformers, then the detector, then the configured
                language.

        Returns:
            The utterance, and the language code the engine transcribed in.
            The language is never "auto".

        Raises:
            UnresolvedLanguage: no step resolved a language.
        """
        lang = lang or "auto"
        _reject_invalid_audio(audio)
        audio, context = self.transform_audio(audio)
        if lang == "auto" and context.get("stt_lang"):
            lang = context["stt_lang"]
        if lang == "auto":
            try:
                lang, _ = self.detect_language(audio)
            except Exception as e:
                LOG.debug(f"language detection failed, falling back to configured lang: {e}")
                lang = self._configured_lang()
        if lang == "auto":
            # a detector that answers "auto" resolved nothing
            lang = self._configured_lang()
        lang = _reject_unresolved_lang(lang)
        try:
            utterance = self.get_engine(lang).execute(audio, language=lang) or ""
        except ValueError:
            # a plugin can refuse the language before it gives an engine
            engine = self.engines.get(lang) or self.plugin_class
            _reject_unsupported_lang(lang, engine.available_languages)
            raise
        return self.transform_utterance(utterance, lang), lang


def create_app(stt_plugin: str, lang_plugin: str = None, multi: bool = False,
               enable_mcp: bool = False):
    """
    Create and configure a FastAPI app that exposes STT and language-detection endpoints.

    Initializes either a single-model or multi-model container using the provided plugins,
    and registers three endpoints:
    - GET /status: returns service and plugin metadata.
    - POST /stt: accepts raw audio bytes (query params: `lang`, `sample_rate`, `sample_width`),
      optionally performs language detection when `lang=auto`, and returns transcribed text.
    - POST /lang_detect: accepts raw audio bytes and returns detected language and confidence
      (supports `valid_langs` query param).

    Parameters:
        stt_plugin: Name or identifier of the STT plugin to load.
        lang_plugin: Name or identifier of an optional language-detection plugin.
        multi: If True, use a MultiModelContainer (one engine per language).
        enable_mcp: If True, mount the MCP server at /mcp (requires the `mcp` extra).

    Returns:
        tuple: (app, model) where `app` is the configured FastAPI application and `model` is
            the initialized ModelContainer or MultiModelContainer instance.
    """
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    if multi:
        model = MultiModelContainer(stt_plugin, lang_plugin)
    else:
        model = ModelContainer(stt_plugin, lang_plugin)

    @app.exception_handler(InvalidInput)
    @app.exception_handler(UnresolvedLanguage)
    async def unresolved_language(request: Request, exc: ValueError):
        """Answer 400 when the request carries no language or audio the engine can use.

        Every vendor-compat router treats the language as optional, because
        the API it imitates does. A request that resolves no language is a
        request the server cannot answer, which is 400, not 500.
        """
        return JSONResponse(status_code=400, content={"error": str(exc)})

    @app.get("/status")
    def stats(request: Request):
        return {"status": "ok",
                "plugin": stt_plugin,
                "lang_plugin": lang_plugin}

    @app.post("/stt", response_class=PlainTextResponse)
    async def get_stt(request: Request):
        """
        Handle an STT request: read audio from the request body, determine language if requested, and return the transcription.
        
        Parameters:
            request (Request): HTTP request whose body contains raw audio bytes. Query parameters:
                - lang: language code or "auto" (default from Configuration().get("lang", "auto")).
                - sample_rate: sample rate in Hz for the audio (default 16000).
                - sample_width: sample width in bytes (default 2).
        
        Returns:
            str: Transcribed text from the provided audio, or an empty string if no transcription is produced.
        """
        lang = str(request.query_params.get("lang", Configuration().get("lang", "auto"))).lower()
        sr = int(request.query_params.get("sample_rate", 16000))
        sw = int(request.query_params.get("sample_width", 2))
        audio_bytes = await request.body()
        audio = AudioData(audio_bytes, sr, sw)
        return model.process_audio(audio, lang)

    class SttJsonRequest(BaseModel):
        audio_b64: str
        lang: Optional[str] = None
        sample_rate: int = Field(16000, gt=0, le=MAX_SAMPLE_RATE)
        sample_width: int = Field(2, ge=1, le=4)

    @app.post("/stt/json")
    async def get_stt_json(req: SttJsonRequest):
        """Transcribe base64 audio sent in a JSON body.

        Tool-calling clients send JSON arguments and cannot send a raw byte
        body, so this is the /stt that UTCP clients call. A WAV file is
        decoded with its own format; other bytes are raw PCM at sample_rate
        and sample_width.

        Returns:
            ``{"text": ..., "lang": ...}``, with the language the engine used.
            HTTP 400 when audio_b64 is empty, is not base64, or is a WAV file
            that cannot be read; HTTP 422 for an impossible sample_rate or
            sample_width.
        """
        try:
            audio_bytes = base64.b64decode(req.audio_b64, validate=True)
        except binascii.Error as e:
            raise HTTPException(status_code=400, detail=f"audio_b64 is not valid base64: {e}")
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="audio_b64 is empty")
        try:
            audio = to_audio_data(audio_bytes, req.sample_rate, req.sample_width)
        except (wave.Error, EOFError) as e:
            raise HTTPException(status_code=400, detail=f"audio_b64 is not a readable WAV file: {e!r}")
        lang = str(req.lang or Configuration().get("lang", "auto")).lower()
        text, lang = model.transcribe(audio, lang)
        return {"text": text, "lang": lang}

    @app.post("/lang_detect")
    async def get_lang(request: Request):
        valid_param = request.query_params.get("valid_langs")
        valid = valid_param.split(",") if valid_param else None
        if valid and len(valid) == 1:
            return {"lang": valid[0], "conf": 1.0}
        audio_bytes = await request.body()
        try:
            lang, prob = model.detect_language(audio_bytes, valid_langs=valid)
        except NotImplementedError as exc:
            # the plugin cannot detect language at all; a 500 here reads as a
            # server fault, 501 names the limitation
            raise HTTPException(status_code=501, detail=str(exc)) from exc
        return {"lang": lang, "conf": prob}

    from ovos_stt_http_server.routers.chromium import make_chromium_router
    from ovos_stt_http_server.utcp import make_utcp_router
    from ovos_stt_http_server.routers.deepgram import make_deepgram_router
    app.include_router(make_chromium_router(model))
    app.include_router(make_utcp_router(model))
    # vosk-webrtc needs the optional aiortc dependency
    try:
        from ovos_stt_http_server.routers.vosk_webrtc import make_vosk_webrtc_router
        app.include_router(make_vosk_webrtc_router(model))
    except ImportError:
        LOG.debug("aiortc not installed; skipping vosk-webrtc router")
    from ovos_stt_http_server.routers.openai_whisper import make_openai_whisper_router
    app.include_router(make_openai_whisper_router(model, translator=_load_translator()))
    from ovos_stt_http_server.routers.whisper_cpp_server import make_whisper_cpp_server_router
    app.include_router(make_whisper_cpp_server_router(model))
    from ovos_stt_http_server.routers.speechmatics import make_speechmatics_router
    app.include_router(make_speechmatics_router(model))
    from ovos_stt_http_server.routers.google_stt import make_google_stt_router
    app.include_router(make_google_stt_router(model))
    from ovos_stt_http_server.routers.wit_ai import make_wit_ai_router
    app.include_router(make_wit_ai_router(model))
    from ovos_stt_http_server.routers.assemblyai import make_assemblyai_router
    app.include_router(make_assemblyai_router(model))
    from ovos_stt_http_server.routers.azure_stt import make_azure_stt_router
    app.include_router(make_azure_stt_router(model))
    from ovos_stt_http_server.routers.ibm_watson_stt import make_ibm_watson_stt_router
    app.include_router(make_ibm_watson_stt_router(model))
    from ovos_stt_http_server.routers.aws_transcribe import make_aws_transcribe_router
    app.include_router(make_aws_transcribe_router(model))
    app.include_router(make_deepgram_router(model))
    from ovos_stt_http_server.routers.vosk_server import make_vosk_server_router
    app.include_router(make_vosk_server_router(model))
    from ovos_stt_http_server.routers.kaldi_gstreamer import make_kaldi_gstreamer_router
    app.include_router(make_kaldi_gstreamer_router(model))
    from ovos_stt_http_server.routers.gladia import make_gladia_router
    app.include_router(make_gladia_router(model))
    from ovos_stt_http_server.routers.elevenlabs_scribe import make_elevenlabs_scribe_router
    app.include_router(make_elevenlabs_scribe_router(model))
    from ovos_stt_http_server.routers.groq import make_groq_router
    app.include_router(make_groq_router(model))

    # Mount MCP server only when explicitly requested via --mcp.
    if enable_mcp:
        try:
            from ovos_stt_http_server.mcp_server import mount_mcp
            mount_mcp(app, model)
        except ImportError:
            LOG.warning("MCP was requested (--mcp) but the optional dependency "
                        "is not installed; skipping MCP server. "
                        'Enable with: pip install "ovos-stt-http-server[mcp]"')

    return app, model


def start_stt_server(engine: str,
                     lang_engine: str = None,
                     multi: bool = False,
                     enable_mcp: bool = False) -> tuple:
    """
    Initialize and return a configured FastAPI STT server and its model container.

    Parameters:
        engine: STT plugin name to load.
        lang_engine: Optional language-detection plugin name.
        multi: If True, load one engine per language via MultiModelContainer.
        enable_mcp: If True, mount the MCP server at /mcp (requires the `mcp` extra).

    Returns:
        tuple: (app, model) — the FastAPI application and the model container.
    """
    app, engine = create_app(engine, lang_engine, multi, enable_mcp)
    return app, engine