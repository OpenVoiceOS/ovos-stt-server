# Licensed under the Apache License, Version 2.0
"""Translation of a transcript to English."""
from fastapi import HTTPException
from ovos_utils.log import LOG


def transcribe_to_english(model, audio, lang: str, translator) -> str:
    """Transcribe audio, and translate the text to English, or raise."""
    if hasattr(model, "transcribe_source"):
        transcript, lang = model.transcribe_source(audio, lang)
    else:  # a model object with process_audio alone
        transcript = model.process_audio(audio, lang) or ""
    return translate_to_english(transcript, lang, translator)


def translate_to_english(transcript: str, lang: str, translator) -> str:
    """Translate a transcript to English, or raise.

    Args:
        transcript: the text to translate.
        lang: the language of the transcript, or "auto" when it is not known.
        translator: an OVOS ``LanguageTranslator``, or None.

    Raises:
        HTTPException: 501 with no translator, 502 when the translator fails.
    """
    if not transcript or lang.lower().split("-")[0] == "en":
        return transcript
    if translator is None and lang == "auto":
        raise HTTPException(
            status_code=501,
            detail="This server could not find the language of the speech, and it "
                   "has no translate plugin. Name the language in the 'language' "
                   "field, if the route has one. Or install a language detection "
                   "plugin (--lang-engine) or a translate plugin on the server.")
    if translator is None:
        raise HTTPException(
            status_code=501,
            detail="This server has no translate plugin. Configure one in the "
                   "'language' section of mycroft.conf.")
    try:
        translation = translator.translate(
            transcript, target="en", source=None if lang == "auto" else lang)
    except Exception as e:
        LOG.exception("the translate plugin failed")
        raise HTTPException(status_code=502, detail="The translate plugin failed.") from e
    if not translation:
        raise HTTPException(status_code=502, detail="The translate plugin gave no text.")
    return translation
