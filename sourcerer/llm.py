"""Article summaries via the Groq chat-completions API."""

import os

from groq import Groq

API_KEY = os.getenv('GROQ_API_KEY')
MODEL = "llama-3.3-70b-versatile"

# Summarise captured pages with the Groq LLM
USE_LLM = True

SYSTEM_PROMPT = (
    "Du bist sehr schlau und kannst daher Texte sher kurz und prägnant zusammenfassen. "
    "Du bekommst Texte von websiten bei denen User oft vergessen worum es in dem Artikel der Seite ging "
    "Fasse den Text in 3 bis maximal 5 kurzen Sätzen auf Deutsch zusammen. "
)


def build_prompt(text: str) -> str:
    """User prompt asking for a 3-5 sentence summary of ``text``."""
    prompt= f"""Du erhältst einen Artikel von einer Webseite. Viele Leute vergessen schnell worum es in dem Artikel ging da er zu lang ist.
                Fasse den Artikel in 3 bis maximal 5 kurzen Sätzen zusammen. Gebe sonst keine weiteren Informationen oder Erklärungen. 
                Gebe nur die Zusammenfassung auf Deutsch zurück und nichts anderes.
                
                Das ist der Artikel:
                
                {text.strip()}
            """

    return prompt


def summarize_text(txt: str) -> str:
    """Summarise ``txt`` with the Groq model :data:`MODEL`."""
    client = Groq(api_key=API_KEY)
    prompt = build_prompt(txt)
    chat_completion = client.chat.completions.create(
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        model=MODEL,
    )

    return chat_completion.choices[0].message.content
