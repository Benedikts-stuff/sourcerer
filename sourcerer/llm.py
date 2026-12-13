"""Optional article summaries via the Groq chat-completions API.

Summaries are only requested when the ``GROQ_API_KEY`` environment variable is
set; without it, snippets are stored without a summary. They are written in
English unless ``SOURCERER_SUMMARY_LANG`` selects another supported language
(``de`` for German).
"""

import os
from typing import Callable, Dict, Optional, Tuple

from groq import Groq

API_KEY_ENV = "GROQ_API_KEY"
SUMMARY_LANG_ENV = "SOURCERER_SUMMARY_LANG"
DEFAULT_SUMMARY_LANG = "en"
MODEL = "llama-3.3-70b-versatile"

# Summarise captured pages with the Groq LLM (if an API key is available)
USE_LLM = True


def api_key() -> Optional[str]:
    """The Groq API key from the environment, or ``None``."""
    return os.environ.get(API_KEY_ENV) or None


def summaries_enabled() -> bool:
    """Whether captured pages should be summarised."""
    return USE_LLM and api_key() is not None


# Prompts per summary language. The German ones are the original prompts.
_SYSTEM_PROMPT_DE = (
    "Du bist sehr schlau und kannst daher Texte sher kurz und prägnant zusammenfassen. "
    "Du bekommst Texte von websiten bei denen User oft vergessen worum es in dem Artikel der Seite ging "
    "Fasse den Text in 3 bis maximal 5 kurzen Sätzen auf Deutsch zusammen. "
)

_SYSTEM_PROMPT_EN = (
    "You are good at summarising texts briefly and precisely. "
    "You receive texts from web pages whose content users tend to forget quickly. "
    "Summarise the text in 3 to at most 5 short sentences in English. "
)


def _user_prompt_de(text: str) -> str:
    prompt = f"""Du erhältst einen Artikel von einer Webseite. Viele Leute vergessen schnell worum es in dem Artikel ging da er zu lang ist.
                Fasse den Artikel in 3 bis maximal 5 kurzen Sätzen zusammen. Gebe sonst keine weiteren Informationen oder Erklärungen. 
                Gebe nur die Zusammenfassung auf Deutsch zurück und nichts anderes.
                
                Das ist der Artikel:
                
                {text.strip()}
            """

    return prompt


def _user_prompt_en(text: str) -> str:
    return (
        "You receive an article from a web page. People quickly forget what a long article was about.\n"
        "Summarise the article in 3 to at most 5 short sentences. Do not add any other information "
        "or explanations.\n"
        "Return only the summary, in English, and nothing else.\n\n"
        "This is the article:\n\n"
        f"{text.strip()}\n"
    )


_PROMPTS: Dict[str, Tuple[str, Callable[[str], str]]] = {
    "en": (_SYSTEM_PROMPT_EN, _user_prompt_en),
    "de": (_SYSTEM_PROMPT_DE, _user_prompt_de),
}


def summary_language() -> str:
    """Language code for summaries: ``$SOURCERER_SUMMARY_LANG`` (``en`` or ``de``), default ``en``."""
    code = os.environ.get(SUMMARY_LANG_ENV, "").strip().lower() or DEFAULT_SUMMARY_LANG
    if code not in _PROMPTS:
        print(f"[SUMMARY] Unsupported {SUMMARY_LANG_ENV}={code!r}; using {DEFAULT_SUMMARY_LANG!r}.")
        return DEFAULT_SUMMARY_LANG
    return code


def system_prompt(lang: Optional[str] = None) -> str:
    """System prompt for summaries in ``lang`` (default: :func:`summary_language`)."""
    return _PROMPTS[lang or summary_language()][0]


def build_prompt(text: str, lang: Optional[str] = None) -> str:
    """User prompt asking for a 3-5 sentence summary of ``text`` in ``lang``."""
    return _PROMPTS[lang or summary_language()][1](text)


def summarize_text(txt: str) -> str:
    """Summarise ``txt`` with the Groq model :data:`MODEL` in :func:`summary_language`."""
    lang = summary_language()
    client = Groq(api_key=api_key())
    chat_completion = client.chat.completions.create(
        messages=[
            {"role": "system", "content": system_prompt(lang)},
            {"role": "user", "content": build_prompt(txt, lang)},
        ],
        model=MODEL,
    )

    return chat_completion.choices[0].message.content
