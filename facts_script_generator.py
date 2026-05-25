"""
facts_script_generator.py
==========================
Generates formal educational / documentary-style YouTube Shorts scripts via Groq.
Think: History Channel, Kurzgesagt, or National Geographic in 60 seconds.

Styles available:
  "documentary"  – calm, authoritative narrator voice (default)
  "storytelling" – narrative arc, character-driven, almost like an audiobook
  "journalistic" – investigative, factual, structured like a news report
  "engaging"     – approachable and curious, like a knowledgeable friend explaining
"""

import re
from groq import Groq


# -----------------------------------------------------------------------
# Style map
# -----------------------------------------------------------------------

STYLE_MAP = {
    "documentary": (
        "a calm, authoritative documentary narrator. Measured pacing. "
        "Confident, factual delivery. Let the facts carry the weight. "
        "Sounds like a History Channel or BBC documentary voiceover."
    ),
    "storytelling": (
        "a narrative storyteller. Build the script like a short story — "
        "set the scene, introduce the key figure(s), build tension, deliver the reveal. "
        "Warm but serious. Think Hardcore History podcast condensed to 60 seconds."
    ),
    "journalistic": (
        "a composed journalist or news anchor. Lead with the most important fact, "
        "then provide context. Structured, objective, no filler. "
        "Sounds like a well-written news explainer segment."
    ),
    "engaging": (
        "an enthusiastic but knowledgeable educator — curious, clear, and inviting. "
        "Ask rhetorical questions to draw the viewer in. "
        "Sounds like a great teacher or a well-researched YouTube essayist."
    ),
}


# -----------------------------------------------------------------------
# System prompt
# -----------------------------------------------------------------------

SYSTEM_PROMPT = """You are a professional scriptwriter for educational YouTube Shorts. \
Your scripts are used in documentary-style history and science videos.

VOICE & TONE:
- Formal but accessible. No slang, no memes, no internet humour.
- Write the way a respected documentary narrator speaks — clear, precise, compelling.
- Every sentence earns its place. No filler phrases.
- Vary sentence length: short sentences for impact, longer ones for context.

CONTENT RULES:
- All facts must be accurate and historically verifiable.
- Maximum 300 words (~55 seconds at a natural documentary pace).
- Structure: hook → context → key facts in sequence → closing insight.
- The hook must state the most surprising or significant fact immediately.
- End with a reflection or implication — not a call to action, not "like and subscribe".
- Use [pause] for deliberate dramatic beats. Maximum 3 per script.

IMAGE NOTATION — follow exactly:

RULE 1 — THE IMAGE TAG OPENS THE MOMENT. TEXT FOLLOWS INSIDE IT.
  ✅ CORRECT:  [Image 3 - period map of the region][transition] Zanzibar, 1896. [Image 3 end]
  ❌ WRONG:    Zanzibar, 1896. [Image 3 - period map of the region]

RULE 2 — SINGLE IMAGE FORMAT:
  [Image N - descriptive label][transition]  ...narration...  [Image N end]
  Use [transition] as the standard cut between images. [Image N end] fades out.

RULE 3 — GALLERY FORMAT (for showing multiple related visuals quickly):
  [ListImage1 - desc][transition][ListImage2 - desc][transition][ListImage3 - desc][Image N end]
  A [transition] MUST appear between every pair of ListImages.
  No narration inside a gallery block — spoken words go before or after.

RULE 4 — IMAGE COVERAGE:
  Every 1-3 sentences of narration must have its own image cue.
  Mandatory triggers for a new image:
    - any named person introduced for the first time
    - any specific date or year mentioned
    - any location referenced
    - any statistic or quantity revealed
    - any scene change or new event
  Aim for 8-12 image cues per script. The screen should never be bare.
  Image descriptions should specify real, searchable visuals:
    portraits, historical photographs, maps, period illustrations, documents, flags, architecture.
  Avoid generic descriptions — "portrait of Napoleon Bonaparte" not "image of a general".

SOUND EFFECTS — place in [brackets] on the line they accompany.
Use only effects from the provided list. Use sparingly — 2 to 3 per script maximum.
Appropriate moments: a significant reveal, a dramatic turning point, the closing line.

OUTPUT FORMAT: Raw script text only. No markdown. No preamble. No scene headings.
Begin with the first narration line."""


# -----------------------------------------------------------------------
# Example shown to LLM to calibrate density and tone
# -----------------------------------------------------------------------

EXAMPLE = (
    "[Image 1 - aerial photograph of Zanzibar island][transition] "
    "In 1896, a war began and ended in less than forty minutes. [Image 1 end]\n"
    "[Image 2 - vintage photograph of British Royal Navy warships][transition] "
    "It was fought between the British Empire and the Sultanate of Zanzibar. [Image 2 end]\n"
    "[Image 3 - portrait of Sultan Khalid bin Barghash][transition] "
    "When Sultan Hamad died, his cousin Khalid seized the throne without British approval. [Image 3 end]\n"
    "[Image 4 - reproduction of the British ultimatum telegram][transition] "
    "Britain issued an ultimatum: abdicate by nine o'clock, or face the consequences. [pause] [Image 4 end]\n"
    "[Image 5 - illustration of the Zanzibar palace, 1896][transition] "
    "Khalid refused. He barricaded himself in the palace and assembled a small force. [Image 5 end]\n"
    "[ListImage1 - British warships positioned in the harbour][transition]"
    "[ListImage2 - Zanzibar palace under bombardment][transition]"
    "[ListImage3 - white flag raised over the ruins][Image 6 end]\n"
    "[Image 7 - handwritten record of the bombardment, 9:02 AM][transition] "
    "At nine-oh-two, the British opened fire. By nine-forty, it was over. [dramatic sting] [Image 7 end]\n"
    "[Image 8 - casualty report document from the British records][transition] "
    "Around five hundred Zanzibari soldiers were killed or wounded. "
    "The British suffered one man injured. [Image 8 end]\n"
    "[Image 9 - portrait of Sultan Hamud, the British-approved successor][transition] "
    "Khalid fled to the German consulate. A compliant Sultan was installed by afternoon. [Image 9 end]\n"
    "[Image 10 - entry in the Guinness World Records][transition] "
    "The Anglo-Zanzibar War. Thirty-eight minutes. [pause] "
    "Still the shortest armed conflict in recorded history. [Image 10 end]"
)


# -----------------------------------------------------------------------
# Generation
# -----------------------------------------------------------------------

def generate_facts_script(
    api_key:  str,
    topic:    str,
    context:  str,
    style:    str,
    sfx:      list[str],
    model:    str = "llama-3.3-70b-versatile",
) -> str:
    """
    Call Groq and return the raw documentary-style script string.

    Parameters
    ----------
    api_key  : Groq API key
    topic    : e.g. "the shortest war in history"
    context  : specific facts, dates, names, quotes to include
    style    : one of "documentary" | "storytelling" | "journalistic" | "engaging"
    sfx      : available sound effect names from AssetManager
    model    : Groq model ID
    """
    client = Groq(api_key=api_key)

    sfx_str    = ", ".join(sfx) if sfx else "dramatic sting, transition"
    style_desc = STYLE_MAP.get(style, STYLE_MAP["documentary"])

    user_prompt = (
        f"Write an educational documentary-style YouTube Shorts script in the voice of "
        f"{style_desc}\n\n"
        f"Topic: {topic}\n\n"
        + (f"Key facts and context to include:\n{context}\n\n" if context else "")
        + f"Available sound effects (use 2-3 maximum, ONLY from this list): {sfx_str}\n\n"
        "Follow the image notation rules exactly. Every named person, date, location, "
        "and statistic gets its own [Image N] cue with a specific, searchable description. "
        "Aim for 8-12 image cues. Use [transition] between images.\n\n"
        f"Model your structure and density on this example:\n{EXAMPLE}"
    )

    response = client.chat.completions.create(
        model=model,
        max_tokens=1000,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": user_prompt},
        ],
    )
    return response.choices[0].message.content


# -----------------------------------------------------------------------
# Parsing — same return shape as parse_script() in script_generator.py
# -----------------------------------------------------------------------

RE_IMAGE_TAG  = re.compile(r'\[Image\s*(\d+)\s*-\s*([^\]]+)\]', re.IGNORECASE)
RE_IMAGE_END  = re.compile(r'\[Image\s*(\d+)\s*end\]',           re.IGNORECASE)
RE_LIST_IMAGE = re.compile(r'\[ListImage(\d+)\s*-\s*([^\]]+)\]', re.IGNORECASE)
RE_SFX        = re.compile(r'\[([^\[\]]+)\]')
RE_PAUSE      = re.compile(r'\[(pause|dead silence)\]', re.IGNORECASE)


def parse_facts_script(text: str) -> dict:
    """
    Returns the same dict shape as parse_script() so VideoBuilder and
    AssetManager require zero changes.
    """
    cues:       list[dict] = []
    sfx_events: list[dict] = []

    found_ends = {m.group(1): m for m in RE_IMAGE_END.finditer(text)}

    for m in RE_IMAGE_TAG.finditer(text):
        num  = m.group(1)
        desc = m.group(2).strip()
        fade = num in found_ends
        cues.append({
            "id":           f"Image{num}",
            "type":         "single",
            "desc":         desc,
            "fade_out":     fade,
            "file":         None,
            "file_type":    None,
            "sfx_at_entry": [],
            "start_char":   m.start(),
            "end_char":     found_ends[num].end() if fade else m.end(),
        })

    list_matches = list(RE_LIST_IMAGE.finditer(text))
    for i, lm in enumerate(list_matches):
        cues.append({
            "id":           f"ListImage{lm.group(1)}",
            "type":         "list",
            "desc":         lm.group(2).strip(),
            "fade_out":     (i == len(list_matches) - 1),
            "file":         None,
            "file_type":    None,
            "sfx_at_entry": [],
            "start_char":   lm.start(),
            "end_char":     lm.end(),
        })

    cues.sort(key=lambda c: c["start_char"])

    image_spans = [
        (m.start(), m.end())
        for m in (
            list(RE_IMAGE_TAG.finditer(text))
            + list(RE_IMAGE_END.finditer(text))
            + list(RE_LIST_IMAGE.finditer(text))
        )
    ]

    def _in_span(pos: int) -> bool:
        return any(s <= pos < e for s, e in image_spans)

    for m in RE_SFX.finditer(text):
        inner = m.group(1).strip()
        if _in_span(m.start()):
            continue
        if RE_PAUSE.match(m.group(0)):
            continue
        sfx_events.append({"name": inner, "char_pos": m.start()})

    sfx_needed = sorted({e["name"] for e in sfx_events})

    plain = re.sub(r'\[[^\]]*\]', '', text)
    plain = re.sub(r'\s{2,}', ' ', plain).strip()

    return {
        "raw":        text,
        "cues":       cues,
        "sfx_events": sfx_events,
        "sfx_needed": sfx_needed,
        "plain_text": plain,
    }
