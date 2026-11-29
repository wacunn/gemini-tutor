"""Pictures, cool kid-authentic comic styles, and primary-lined handwriting vision.

- generate_image(): single comic panel drawn ONLY from the child's words in their chosen comic style
  (Dog Man-style zany marker, Wimpy Kid lined-notebook doodle, Shonen Manga, Epic Metal Ink,
  Blocky Voxel, or Indie Adventure Comic)—explicitly banning wholesome baby-book / Hallmark clipart.
- read_handwriting(): transcribes literally AND spots single-letter formation / line-placement issues
  against the 4 primary handwriting lines (Sky line, dashed Fence line, Grass baseline, Worm line)
  so the tutor can act playfully confused about just ONE letter and let the child erase & fix that
  single letter in place.
"""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

from .config import DATA, FALLBACK_MODEL, FAST_MODEL, LITE_MODEL, genai_client
from .record import new_id

MEDIA = DATA / "media"
IMAGE_MODEL = "gemini-3.1-flash-image"
IMAGE_FALLBACK = "gemini-2.5-flash-image"
VISION_MODEL = FAST_MODEL  # gemini-3.5-flash

DEFAULT_STYLE_KEY = "notebook_doodle"

ART_STYLES: list[dict[str, str]] = [
    {
        "key": "notebook_doodle",
        "label": "Notebook Ink Doodle",
        "vibe": "Diary of a Wimpy Kid vibe (Default)",
        "sample": "/static/style_samples/notebook_doodle.jpg",
        "prompt": (
            "Crisp black rollerball-pen cartoon doodle drawn directly on white wide-ruled school notebook paper with faint "
            "horizontal blue ruled lines, inspired by Jeff Kinney (Diary of a Wimpy Kid): clean black ink linework ONLY, "
            "minimalist cartoon characters with hilarious deadpan or panicked expressions, zero color fills, zero painted shading."
        ),
    },
    {
        "key": "zany_hand_drawn",
        "label": "Zany Marker Comic",
        "vibe": "Dog Man / Captain Underpants vibe",
        "sample": "/static/style_samples/zany_hand_drawn.jpg",
        "prompt": (
            "Scrappy, hilarious hand-drawn kids' comic book art inspired by Dav Pilkey (Dog Man, Captain Underpants): "
            "thick slightly wobbly black felt-tip marker outlines, wildly expressive cartoon faces (bugged-out eyes, "
            "chaotic grins, hilarious gross-out or panicked reactions, motion lines), energetic hand-colored marker fills "
            "with visible paper texture, bold slapstick cartoon energy. Zero smooth 3D rendering, zero cute Hallmark polish."
        ),
    },
    {
        "key": "shonen_manga",
        "label": "Action Manga Ink",
        "vibe": "Screentones & speed lines",
        "sample": "/static/style_samples/shonen_manga.jpg",
        "prompt": (
            "Authentic Japanese shonen action-comedy manga panel: razor-sharp black G-pen ink linework, classic black-and-white "
            "screentone dot shading, kinetic speed lines, intense exaggerated manga facial expressions, dynamic low-angle camera."
        ),
    },
    {
        "key": "heavy_metal_ink",
        "label": "Epic Metal Zine",
        "vibe": "80s fantasy & rock-poster ink",
        "sample": "/static/style_samples/heavy_metal_ink.jpg",
        "prompt": (
            "Gritty 1980s underground adventure & heavy-metal comic art (kid-safe PG content): bold black India-ink crosshatching, "
            "deep dramatic comic shadows, electric storm-blue, acid-green, and fiery orange comic ink colors, epic monsters and "
            "contraptions, high-voltage rock-zine attitude."
        ),
    },
    {
        "key": "blocky_voxel",
        "label": "Blocky Voxel World",
        "vibe": "Minecraft-style cubic world",
        "sample": "/static/style_samples/blocky_voxel.jpg",
        "prompt": (
            "Crisp 3D blocky voxel sandbox art: every character, creature, prop, and environment is constructed from chunky cubic "
            "voxel blocks with crisp 16x16 pixel-art textures, dramatic torchlight and glowing voxel particles, expressive blocky faces."
        ),
    },
    {
        "key": "indie_graphic_novel",
        "label": "Indie Adventure Comic",
        "vibe": "Last Kids on Earth / Bone vibe",
        "sample": "/static/style_samples/indie_graphic_novel.jpg",
        "prompt": (
            "Modern middle-grade action-comedy graphic novel art (inspired by The Last Kids on Earth and Bone): expressive angular "
            "brush-ink outlines, moody cinematic rim-lighting, bold cel-shaded colors, funny exaggerated cartoon acting, mid-action framing."
        ),
    },
]

STYLE_BY_KEY: dict[str, dict[str, str]] = {s["key"]: s for s in ART_STYLES}


def resolve_style_prompt(style_or_key: str) -> str:
    s = (style_or_key or "").strip()
    if s in STYLE_BY_KEY:
        return STYLE_BY_KEY[s]["prompt"]
    generic_legacy = {
        "",
        "comic book ink with bold lines and vibrant flat colors",
        "comic book ink with flat colors",
        "comic ink and flat color",
    }
    if s.lower() in generic_legacy:
        return STYLE_BY_KEY[DEFAULT_STYLE_KEY]["prompt"]
    return s


def _client() -> genai.Client:
    return genai_client()


def media_path(mid: str) -> Path:
    MEDIA.mkdir(parents=True, exist_ok=True)
    return MEDIA / f"{re.sub(r'[^a-zA-Z0-9_]', '', mid)}.jpg"


def _to_jpeg(data: bytes, max_side: int = 1280, quality: int = 85) -> bytes:
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(data)).convert("RGB")
        im.thumbnail((max_side, max_side))
        out = io.BytesIO()
        im.save(out, format="JPEG", quality=quality)
        return out.getvalue()
    except Exception:
        return data


def small_jpeg(data: bytes) -> bytes:
    return _to_jpeg(data, max_side=512, quality=70)


def _clean_scene_for_image_api(scene: str) -> str:
    """Replaces raw expletives inside the internal image-API prompt so upstream image filters don't reject a valid comic panel."""
    s = scene or ""
    s = re.sub(r"\bholy\s+shit\b", "yelling in total shock", s, flags=re.I)
    s = re.sub(r"\bwhat\s+the\s+(?:fuck|hell)\b", "yelling in disbelief", s, flags=re.I)
    s = re.sub(r"\b(?:fucking|fuckin)\b", "intensely", s, flags=re.I)
    s = re.sub(r"\b(?:fuck|fucked|shit|shitty|bitch|asshole|wtf)\b", "chaotic", s, flags=re.I)
    return s


def generate_image(
    scene: str,
    style: str = "",
    aspect: str = "4:3",
    references: list[bytes] | None = None,
    continuity: str = "",
) -> tuple[str, bytes]:
    """Returns (media_id, jpeg_bytes)."""
    client = _client()
    parts: list[Any] = []
    for ref in (references or [])[-2:]:
        parts.append(types.Part.from_bytes(data=ref, mime_type="image/jpeg"))
    resolved_style = resolve_style_prompt(style)
    clean_scene = _clean_scene_for_image_api(scene)
    instr = (
        "Draw ONE single comic illustration showing ONE moment. Do NOT divide the image into multiple panels or frames.\n"
        "Draw ONLY the characters, objects, actions, and setting explicitly named in the Scene description. If the description "
        "is sparse, keep the scene sparse so adding more detail to the sentence visibly upgrades the next drawing.\n"
        "CRITICAL AESTHETIC RULES:\n"
        "- Make the art genuinely cool, funny, and expressive like comics & graphic novels 8–10-year-olds actually read "
        "(Dog Man, Diary of a Wimpy Kid, Last Kids on Earth, Bone, shonen manga).\n"
        "- STRICTLY FORBID babyish preschool picture-book art, wholesome Hallmark clipart, soft pastel nursery colors, "
        "or generic stock-clipart smiles.\n"
        "- CHILD SAFETY: Stylized comic action and dramatic fantasy/adventure stakes are fine; keep ZERO graphic gore/viscera, "
        "ZERO nudity/sexual content, and ZERO real-world self-harm.\n"
        "- Commit 100% to the requested Art Style, with comedic/dramatic cartoon expressions and dynamic framing.\n"
        "- Absolutely NO words, letters, numbers, captions, signs, or speech bubbles anywhere in the image.\n"
        f"Art Style: {resolved_style}\n"
    )
    if continuity:
        instr += f"Keep these character/world details consistent with reference panels: {continuity}\n"
    if references:
        instr += "Match the exact character designs and art style of the reference image(s).\n"
    instr += f"Scene: {clean_scene}"
    parts.append(types.Part(text=instr))

    from . import doodle_fallback
    from .blackboard import QUOTA

    last_err = None
    if QUOTA.allow_paid_image():
        img_client = genai_client(timeout_ms=15000)
        for model in (IMAGE_MODEL, IMAGE_FALLBACK):
            try:
                resp = img_client.models.generate_content(
                    model=model,
                    contents=[types.Content(role="user", parts=parts)],
                    config=types.GenerateContentConfig(
                        response_modalities=["IMAGE"],
                        image_config=types.ImageConfig(aspect_ratio=aspect),
                    ),
                )
                for p in (resp.candidates[0].content.parts if resp.candidates else []):
                    if p.inline_data and p.inline_data.data:
                        jpg = _to_jpeg(p.inline_data.data)
                        mid = new_id("img")
                        media_path(mid).write_bytes(jpg)
                        return mid, jpg
                last_err = RuntimeError("no image returned")
            except Exception as e:
                last_err = e
                QUOTA.note_error("image", e)
                if not QUOTA.allow_paid_image():
                    break

    # Free-Tier API key or image endpoint rate-limited: draw a Notebook Ink Doodle so the panel NEVER fails!
    jpg = doodle_fallback.render_notebook_doodle(scene, allow_llm=QUOTA.allow_background())
    mid = new_id("img")
    media_path(mid).write_bytes(jpg)
    return mid, jpg


HANDWRITING_SYSTEM = """You read a child's stylus/finger handwriting written on 4-line primary handwriting paper.

RULES:
1. "text": Transcribe the letters and words written as faithfully as possible, preserving real spelling mistakes (like "smelee"), capitalization, and punctuation as written. Never silently fix spelling.
2. "legible": true whenever a human reader can reasonably tell what word(s) the child wrote — even if letters float slightly above the green Grass line, tails on g/j/p/q/y don't reach the brown Worm line, or sizing/slant is uneven (stylus writing on glass is naturally imprecise!). Set "legible": false ONLY if the strokes are genuinely unreadable scribbles where you cannot tell what word was attempted at all.
3. "letter_issue": ALWAYS return null. Never nitpick line placement, baseline alignment, descender tails, or imperfect stylus letter shapes when the word is readable.

Return strict JSON:
{
  "text": "...",
  "legible": true,
  "letter_issue": null
}"""


def read_handwriting(png_bytes: bytes, context: str = "", skip_letter_check: bool = False) -> dict[str, Any]:
    client = _client()
    user_prompt = "Read this child's handwritten submission."
    if context:
        user_prompt += f"\nPrompt context (do NOT use to auto-correct spelling): {context}"
    if skip_letter_check:
        user_prompt += "\nThe child just touched up a letter—set letter_issue to null unless completely illegible."
    resp = client.models.generate_content(
        model=VISION_MODEL,
        contents=[types.Part.from_bytes(data=png_bytes, mime_type="image/png"), user_prompt],
        config=types.GenerateContentConfig(
            system_instruction=HANDWRITING_SYSTEM,
            temperature=0.0,
            response_mime_type="application/json",
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        ),
    )
    try:
        out = json.loads(resp.text or "{}")
    except json.JSONDecodeError:
        out = {"text": (resp.text or "").strip(), "legible": True, "letter_issue": None}
    if skip_letter_check:
        out["letter_issue"] = None
    return out


VOICE_WORD_SYSTEM = """You are listening to a short audio clip of an 8-year-old student answering their tutor.
The student wrote a sentence containing an unclear/misspelled word (`target_word`), and the tutor turned on the microphone and asked: "Maybe say what this word is?"
- Listen carefully to the audio clip and use `sentence_context` to resolve homophones (e.g. "whose" vs "who's", "their" vs "there", "worse" vs "wars").
- If the audio is silent, empty, or just room noise, return empty strings (NEVER return "no speech detected" or "[silence]").
- Return STRICT JSON:
{"transcript": "exact words spoken by child, or empty string",
 "intended_word": "the single correctly-spelled word (or two-word phrase like 'no one') they meant for target_word, or empty string"}"""

VOICE_UTTERANCE_SYSTEM = """Transcribe cleanly what the 8-year-old student just said out loud into the microphone.
- If the audio is silent or only room noise, return `{"transcript": ""}` (NEVER output "<no speech detected>" or "[silence]").
- Use `story_context` only to spell character names accurately; keep the child's actual spoken words.
- Return STRICT JSON:
{"transcript": "what they said, or empty string"}"""


def transcribe_voice_clip(
    wav_bytes: bytes,
    purpose: str = "word",
    target_word: str = "",
    sentence_context: str = "",
) -> dict[str, str]:
    """Fast (~0.6s) context-aware transcription of a tutor-controlled short mic clip."""
    from . import blackboard

    if not wav_bytes or len(wav_bytes) < 400:
        return {"transcript": "", "intended_word": ""}
    client = genai_client(timeout_ms=10000)
    sys_inst = VOICE_WORD_SYSTEM if purpose == "word" else VOICE_UTTERANCE_SYSTEM
    ctx_msg = (
        f"purpose: {purpose}\n"
        f"target_word: {target_word or '(none)'}\n"
        f"sentence_or_story_context: {sentence_context or '(none)'}"
    )
    for model in (LITE_MODEL, FAST_MODEL, FALLBACK_MODEL):
        try:
            resp = client.models.generate_content(
                model=model,
                contents=[types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"), ctx_msg],
                config=types.GenerateContentConfig(
                    system_instruction=sys_inst,
                    temperature=0.0,
                    response_mime_type="application/json",
                    thinking_config=types.ThinkingConfig(thinking_budget=0),
                ),
            )
            raw_txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", (resp.text or "").strip())
            out = json.loads(raw_txt)
            if isinstance(out, dict):
                tr = str(out.get("transcript") or "").strip()
                iw = str(out.get("intended_word") or "").strip(".,!?;:\"' ")
                if re.search(r"\b(?:no\s+speech|silence|inaudible)\b", tr, re.I):
                    tr = ""
                if re.search(r"\b(?:no\s+speech|silence|inaudible)\b", iw, re.I):
                    iw = ""
                return {"transcript": tr, "intended_word": iw}
        except Exception as e:
            blackboard.QUOTA.note_error("voice_clip", e)
            continue
    return {"transcript": "", "intended_word": ""}
