"""Ontario Grade 2, Grade 3 & Grade 4 Language Curriculum (2023) Report Card & Adaptive Escalator.

Tracks longitudinal mastery across 24 sourced expectations spanning:
- Grade 2 Foundations (Prerequisite Bridge): B2 Phonics/Affixes, B3 Sentence Types/Core Grammar/Proper Nouns & Lists, C/D Sequencing & Simple Inferences
- Grade 3–4 Strand B3: Syntax, Sentence Structure, Grammar & Conventions (including Dialogue)
- Grade 3–4 Strand B2: Phonics, Orthography, Morphology & Vocabulary
- Grade 3–4 Strand C: Reading Comprehension, Multi-Source Synthesis, Inference, Point of View & Craft
- Grade 3–4 Strand D: Causal Story/Idea Architecture, Multi-Genre Drafting, Voice, Revision & Keyboarding

Adaptive Diagnostic Rule (Grade − 1 Entry):
- Adaptive testing begins at `max(1, enrolled_grade - 1)` to guarantee quick early wins and zero frustration.
- When prior-grade foundations are solid, the learner scales up rapidly to their enrolled grade.
- When specific prior-grade gaps are detected, those gaps are flagged and repaired BEFORE escalating
  that skill band to enrolled-grade expectations.

Levels follow Ontario's 4-level achievement scale:
  0 = Not yet assessed
  1 = Emerging (needs heavy scaffolding)
  2 = Approaching (succeeds with light prompts)
  3 = Solid — Expectation Met (applies independently on first try)
  4 = Extending — Next-Grade Expectation (sustained, complex application)
"""

from __future__ import annotations

import re
from typing import Any

from .record import now_iso

ONTARIO_EXPECTATIONS: list[dict[str, Any]] = [
    # ---- Grade 2 Foundations (Ontario 2023 · Prerequisite Bridge for Grade 3+) ----
    {
        "id": "G2_B2.1_2_phonics",
        "grade": 2,
        "code": "Gr.2 B2.1–B2.2",
        "strand": "Grade 2 Foundations (Prerequisite Check · B2/B3/C)",
        "name": "Phonics, Vowel Teams & Orthography",
        "desc": "Decodes and spells regular 1–2 syllable words with blends, digraphs, silent-e, FLSZ (-ff/-ll/-ss/-zz), -ck, and vowel teams (ai/ay, ee/ea, oi/oy, ou/ow).",
        "prereq_for": ["B2.1_2_orthography"],
    },
    {
        "id": "G2_B2.3_inflections",
        "grade": 2,
        "code": "Gr.2 B2.3",
        "strand": "Grade 2 Foundations (Prerequisite Check · B2/B3/C)",
        "name": "Base Words & Everyday Prefixes/Suffixes",
        "desc": "Builds and spells words using base words with common endings (-s, -es, -ed, -ing, -er, -est, -ful, -less) and prefixes (un-, re-).",
        "prereq_for": ["B2.3_morphology"],
    },
    {
        "id": "G2_B3.1_sentence_types",
        "grade": 2,
        "code": "Gr.2 B3.1",
        "strand": "Grade 2 Foundations (Prerequisite Check · B2/B3/C)",
        "name": "Sentence Types & Complete Thoughts (. ! ?)",
        "desc": "Identifies and writes declarative, interrogative, imperative, and exclamatory sentences, including basic compound joins (and, but, so).",
        "prereq_for": ["B3.1_simple", "B3.1_compound"],
    },
    {
        "id": "G2_B3.2_core_grammar",
        "grade": 2,
        "code": "Gr.2 B3.2",
        "strand": "Grade 2 Foundations (Prerequisite Check · B2/B3/C)",
        "name": "Core Grammar ('To Be', Pronouns & Comparisons)",
        "desc": "Uses forms of 'to be' (am/is/are/was/were), personal pronouns, comparative/superlative adjectives (-er/-est), conjunctions, and adverbs accurately.",
        "prereq_for": ["B3.2_grammar"],
    },
    {
        "id": "G2_B3.3_caps_lists",
        "grade": 2,
        "code": "Gr.2 B3.3",
        "strand": "Grade 2 Foundations (Prerequisite Check · B2/B3/C)",
        "name": "Proper Nouns, List Commas & Possessives",
        "desc": "Capitalizes proper nouns and sentence starts, uses commas to separate items in lists, and applies possessive apostrophes and basic speech quotes.",
        "prereq_for": ["B3.3_mechanics", "B3.3_dialogue"],
    },
    {
        "id": "G2_C1_3_sequence_infer",
        "grade": 2,
        "code": "Gr.2 C1.3 / C3.2 / D1.4",
        "strand": "Grade 2 Foundations (Prerequisite Check · B2/B3/C)",
        "name": "Sequencing, Text Features & Simple Inferences",
        "desc": "Sequences chronological events (Beginning–Middle–End), uses titles/illustrations, and draws simple 1-step inferences from stated and implied clues.",
        "prereq_for": ["C2.3_inference", "D1.2_4_architecture"],
    },
    # Strand B3: Sentence Structure, Grammar & Conventions (Grade 3–4)
    {
        "id": "B3.1_simple",
        "grade": 3,
        "code": "Gr.3 B3.1",
        "strand": "Sentences & Conventions (B3)",
        "name": "Complete Simple Sentences",
        "desc": "Writes complete thoughts with an explicit subject and finite verb (zero fragments).",
    },
    {
        "id": "B3.1_boundaries",
        "grade": 3,
        "code": "Gr.3 B3.1",
        "strand": "Sentences & Conventions (B3)",
        "name": "Sentence Boundary Control",
        "desc": "Separates distinct events cleanly instead of chaining run-ons with 'and then'.",
    },
    {
        "id": "B3.1_compound",
        "grade": 3,
        "code": "Gr.3–4 B3.1",
        "strand": "Sentences & Conventions (B3)",
        "name": "Compound Sentences (and / but / so)",
        "desc": "Joins independent clauses with coordinating conjunctions showing contrast or result.",
    },
    {
        "id": "B3.1_complex",
        "grade": 3,
        "code": "Gr.3–4 B3.1",
        "strand": "Sentences & Conventions (B3)",
        "name": "Complex Sentences & Adverbial Clauses",
        "desc": "Constructs causal/temporal/conditional clauses using when, because, if, before, after, while, although.",
    },
    {
        "id": "B3.2_grammar",
        "grade": 3,
        "code": "Gr.3–4 B3.2",
        "strand": "Sentences & Conventions (B3)",
        "name": "Grammar & Prepositional Elaboration",
        "desc": "Uses tense consistency, possessives, and prepositional phrases (Gr. 4 B3.1/B3.2) to add precision.",
    },
    {
        "id": "B3.3_mechanics",
        "grade": 3,
        "code": "Gr.3 B3.3",
        "strand": "Sentences & Conventions (B3)",
        "name": "Capitals, End Punctuation & Apostrophes",
        "desc": "Applies sentence-initial capitals, title capitals, . ! ? end marks, and contraction apostrophes.",
    },
    {
        "id": "B3.3_dialogue",
        "grade": 3,
        "code": "Gr.3–4 B3.3",
        "strand": "Sentences & Conventions (B3)",
        "name": "Direct Speech & Dialogue Punctuation",
        "desc": "Writes character dialogue and punctuates direct speech with quotation marks, commas, and capitals.",
    },
    # Strand B2: Spelling & Vocabulary (Grade 3–4)
    {
        "id": "B2.1_2_orthography",
        "grade": 3,
        "code": "Gr.3 B2.1–B2.2",
        "strand": "Spelling, Morphology & Vocabulary (B2)",
        "name": "Phonics & Positional Orthography",
        "desc": "Applies phonemic segmentation and position rules (-ck, -tch, -dge, vowel teams).",
    },
    {
        "id": "B2.3_morphology",
        "grade": 3,
        "code": "Gr.3 B2.3 / Gr.4 B2.1",
        "strand": "Spelling, Morphology & Vocabulary (B2)",
        "name": "Morphological Spelling (Bases & Affixes)",
        "desc": "Applies prefixes, suffixes, 1-1-1 consonant doubling, drop-e, and y-to-i rules.",
    },
    {
        "id": "B2.4_vocabulary",
        "grade": 3,
        "code": "Gr.3 B2.4 / Gr.4 B2.2",
        "strand": "Spelling, Morphology & Vocabulary (B2)",
        "name": "Precise Vocabulary & Vivid Verbs",
        "desc": "Selects specific verbs, nouns, and modifiers to convey exact meaning and tone.",
    },
    # Strand C: Comprehension, Inference, Research Synthesis & Literary Craft (Grade 3–4)
    {
        "id": "C1.2_3_craft",
        "grade": 3,
        "code": "Gr.3–4 C1.2–C1.4",
        "strand": "Comprehension, Research & Literary Craft (C1–C3)",
        "name": "Text Forms, Visual Meaning & Literary Devices",
        "desc": "Applies genre structures (narrative/expository/persuasive), visual-text interplay, and devices (onomatopoeia, simile, metaphor).",
    },
    {
        "id": "C1.5_pov",
        "grade": 3,
        "code": "Gr.3–4 C1.5 / D2.4",
        "strand": "Comprehension, Research & Literary Craft (C1–C3)",
        "name": "Point of View & Character Perspective",
        "desc": "Maintains consistent 1st/3rd-person narration and contrasts competing character perspectives.",
    },
    {
        "id": "C2.2_4_synthesis",
        "grade": 3,
        "code": "Gr.3–4 C2.2, C2.4, D1.3",
        "strand": "Comprehension, Research & Literary Craft (C1–C3)",
        "name": "Multi-Source Research & Main-Idea Synthesis",
        "desc": "Extracts key facts across 3+ sources and synthesizes them into a unified topic-and-detail paragraph.",
    },
    {
        "id": "C2.3_inference",
        "grade": 3,
        "code": "Gr.3–4 C2.3, C3.2",
        "strand": "Comprehension, Research & Literary Craft (C1–C3)",
        "name": "Inference & Evidence Evaluation",
        "desc": "Draws causal inferences from stated/implied text facts and evaluates accuracy across sources.",
    },
    # Strand D: Composition, Story Architecture & Keyboarding (Grade 3–4)
    {
        "id": "D1.2_4_architecture",
        "grade": 3,
        "code": "Gr.3–4 D1.1–D1.4",
        "strand": "Story Architecture & Composition (D1–D3)",
        "name": "Causal Story & Idea Architecture",
        "desc": "Plans Beginning–Middle–End arcs linked causally ('but / therefore') and sequences chapters/sections.",
    },
    {
        "id": "D2.1_3_drafting",
        "grade": 3,
        "code": "Gr.3–4 D2.1, D2.3, D2.4",
        "strand": "Story Architecture & Composition (D1–D3)",
        "name": "Sustained Drafting, Voice & Genre",
        "desc": "Drafts extended narrative, informational, or persuasive pieces with distinct voice and point of view.",
    },
    {
        "id": "D2.5_6_revision",
        "grade": 3,
        "code": "Gr.3–4 D2.5–D2.6",
        "strand": "Story Architecture & Composition (D1–D3)",
        "name": "Revision, Expansion & Self-Editing",
        "desc": "Revises drafts to strengthen causal detail/word choice and edits own mechanics and spelling.",
    },
    {
        "id": "D2.2_keyboarding",
        "grade": 4,
        "code": "Gr.4 D2.2",
        "strand": "Story Architecture & Composition (D1–D3)",
        "name": "Keyboarding Fluency",
        "desc": "Develops comfortable, increasingly fluent keyboarding during authentic composition.",
    },
]

EXP_BY_ID: dict[str, dict[str, Any]] = {e["id"]: e for e in ONTARIO_EXPECTATIONS}

LEVEL_LABELS = {
    0: "Not yet assessed",
    1: "Level 1 · Emerging",
    2: "Level 2 · Approaching",
    3: "Level 3 · Solid (Met)",
    4: "Level 4 · Extending+",
}


def default_report_card() -> dict[str, Any]:
    skills = {}
    for exp in ONTARIO_EXPECTATIONS:
        skills[exp["id"]] = {
            "level": 0,
            "trend": "new",
            "attempts": 0,
            "evidence": "",
            "updated": "",
            "history": [],
        }
    return {"skills": skills, "mastery_tier": 1, "updated": ""}


def ensure_report_card(rec: dict[str, Any]) -> dict[str, Any]:
    rc = rec.get("report_card")
    if not isinstance(rc, dict) or "skills" not in rc:
        rc = default_report_card()
        rec["report_card"] = rc
    for exp in ONTARIO_EXPECTATIONS:
        rc["skills"].setdefault(
            exp["id"],
            {"level": 0, "trend": "new", "attempts": 0, "evidence": "", "updated": "", "history": []},
        )
    rc.setdefault("mastery_tier", compute_mastery_tier(rc))
    return rc


def compute_adaptive_placement(rec: dict[str, Any] | None, rc: dict[str, Any] | None = None) -> dict[str, Any]:
    """Grade-Minus-One Adaptive Diagnostic Placement Engine.

    Starts adaptive screening at `max(1, enrolled_grade - 1)` so early attempts feel achievable,
    rapidly scales up to `enrolled_grade` once prior-grade foundations are verified solid, and
    identifies specific prior-grade gaps to strengthen BEFORE escalating those skills.
    """
    enrolled_grade = max(1, min(12, int((rec or {}).get("grade") or 3)))
    start_grade = max(1, enrolled_grade - 1)
    rc_eff = rc if isinstance(rc, dict) and "skills" in rc else ((rec or {}).get("report_card") or default_report_card())
    sk = rc_eff.get("skills") or {}
    sa = (rec or {}).get("skill_arcade") or {}
    arcade_prereq_gaps = sa.get("prereq_gaps") or {}

    # Inspect prior-grade expectations (Grade 2 for Grade 3 learners; Grade 3 for Grade 4+ learners; Grade 2 for Grade 2 learners)
    prereq_band = 2 if enrolled_grade <= 3 else 3
    prereq_exps = [e for e in ONTARIO_EXPECTATIONS if int(e.get("grade") or 3) == prereq_band]

    gaps: list[dict[str, Any]] = []
    solid_prereqs = 0
    assessed_prereqs = 0
    for exp in prereq_exps:
        eid = exp["id"]
        st = sk.get(eid) or {}
        lvl = int(st.get("level") or 0)
        if lvl > 0:
            assessed_prereqs += 1
        if lvl >= 3:
            solid_prereqs += 1
        elif lvl in (1, 2):
            gaps.append({
                "id": eid,
                "code": exp["code"],
                "name": exp["name"],
                "grade": prereq_band,
                "level": lvl,
                "source": "report_card",
                "unlocks": list(exp.get("prereq_for") or []),
            })

    # Merge any active Skill Arcade Grade-minus-1 diagnostic misses not already listed
    seen_gap_ids = {g["id"] for g in gaps}
    for sub_id, ginfo in arcade_prereq_gaps.items():
        if not isinstance(ginfo, dict) or int(ginfo.get("misses") or 0) <= 0:
            continue
        ont_id = str(ginfo.get("ontario") or sub_id)
        if ont_id in seen_gap_ids:
            continue
        seen_gap_ids.add(ont_id)
        exp_meta = EXP_BY_ID.get(ont_id) or {}
        gaps.append({
            "id": ont_id,
            "code": exp_meta.get("code") or f"Gr.{prereq_band} Bridge",
            "name": ginfo.get("label") or exp_meta.get("name") or sub_id,
            "grade": int(ginfo.get("grade") or prereq_band),
            "level": 1,
            "source": "skill_arcade",
            "misses": int(ginfo.get("misses") or 1),
            "unlocks": list(exp_meta.get("prereq_for") or []),
        })

    # Also check if enrolled-grade skills are already solid (e.g. established Grade 3 learner)
    enrolled_exps = [e for e in ONTARIO_EXPECTATIONS if int(e.get("grade") or 3) == min(4, max(2, enrolled_grade))]
    enrolled_solid = sum(1 for e in enrolled_exps if int((sk.get(e["id"]) or {}).get("level") or 0) >= 3)
    enrolled_extending = sum(1 for e in enrolled_exps if int((sk.get(e["id"]) or {}).get("level") or 0) >= 4)

    if gaps:
        scale_status = "bridging_prior_grade"
        active_grade = start_grade
        ready_for_grade = False
        summary = (
            f"Strengthening {len(gaps)} Grade {prereq_band} foundation skill(s) before scaling those areas to Grade {enrolled_grade} "
            f"(no frustration wall)."
        )
    elif assessed_prereqs == 0 and enrolled_solid == 0:
        scale_status = "calibrating_grade_minus_1"
        active_grade = start_grade
        ready_for_grade = False
        summary = (
            f"Starting adaptive check at Grade {start_grade} (Grade − 1) — will fast-track to Grade {enrolled_grade} "
            f"after quick mastery or flag any prior-grade gaps to reinforce first."
        )
    elif enrolled_extending >= 3 and enrolled_solid >= 6:
        scale_status = "extending"
        active_grade = min(enrolled_grade + 1, 5)
        ready_for_grade = True
        summary = f"Grade {enrolled_grade} foundations solid — extending smoothly into Grade {active_grade} challenges."
    else:
        scale_status = "at_grade_level"
        active_grade = enrolled_grade
        ready_for_grade = True
        summary = f"Grade {prereq_band} foundations clear — operating at Grade {enrolled_grade} target level."

    return {
        "enrolled_grade": enrolled_grade,
        "start_grade": start_grade,
        "prereq_grade": prereq_band,
        "active_grade": active_grade,
        "scale_status": scale_status,
        "ready_for_grade_level": ready_for_grade,
        "prereq_gaps": gaps,
        "prereq_solid_count": solid_prereqs,
        "prereq_total_count": len(prereq_exps),
        "summary": summary,
    }


def compute_mastery_tier(rc: dict[str, Any], panel_count: int = 0) -> int:
    """Determines the active pedagogical challenge tier (1..5) from skill mastery + project depth."""
    sk = (rc or {}).get("skills") or {}
    l_g2_sent = sk.get("G2_B3.1_sentence_types", {}).get("level", 0)
    l_g2_caps = sk.get("G2_B3.3_caps_lists", {}).get("level", 0)
    l_simple = sk.get("B3.1_simple", {}).get("level", 0)
    l_bound = sk.get("B3.1_boundaries", {}).get("level", 0)
    l_comp = max(sk.get("B3.1_compound", {}).get("level", 0), sk.get("B3.1_complex", {}).get("level", 0))
    l_dial = sk.get("B3.3_dialogue", {}).get("level", 0)
    l_elab = max(sk.get("B3.2_grammar", {}).get("level", 0), sk.get("B2.4_vocabulary", {}).get("level", 0))

    # If explicit Grade 2 sentence/mechanics gaps are flagged (Level 1), hold cleanly at Tier 1 to avoid frustration!
    has_g2_core_gap = (l_g2_sent == 1 or l_g2_caps == 1)

    # Also allow gradual escalation inside a long comic book as panels accumulate
    tier = 1
    if not has_g2_core_gap and (l_simple >= 3 or panel_count >= 5):
        tier = 2  # Compound & Complex causal links (but / so / when / because / if)
    if not has_g2_core_gap and ((l_simple >= 3 and l_comp >= 3) or panel_count >= 12):
        tier = 3  # Direct Speech Bubbles & Dialogue Punctuation ("...", yelled X.)
    if (tier >= 3 and l_dial >= 3 and l_bound >= 3) or panel_count >= 25:
        tier = 4  # Prepositional scene-openers, vivid verb revision & 2-sentence captions (Gr. 4 B3.1/D2.3)
    if (tier >= 4 and l_elab >= 3) or panel_count >= 45:
        tier = 5  # Multi-sentence paragraphs, parallel subplots ("Meanwhile..."), and independent proofreading
    return tier


TIER_DESCRIPTIONS: dict[int, dict[str, str]] = {
    1: {
        "name": "Tier 1 · Crisp Complete Clauses (Gr. 3 B3.1 / B3.3)",
        "rule": "Every panel/step requires 1 complete sentence (Who/What + Does What + Capital & .!?).",
        "prompt_hint": "Write one complete sentence (Who + Does What) with a capital and period.",
    },
    2: {
        "name": "Tier 2 · Causal & Temporal Sentences (Gr. 3 B3.1 Compound/Complex)",
        "rule": "Connect cause, contrast, or timing using 'when', 'because', 'but', 'so', 'before', or 'while'.",
        "prompt_hint": "Write a complete sentence using 'when', 'because', 'but', or 'so' to show cause and effect.",
    },
    3: {
        "name": "Tier 3 · Action + Direct Speech / Dialogue (Gr. 3 B3.3 Dialogue)",
        "rule": "Combine scene action with character speech—either a comic dialogue line or punctuated quotation marks (\"...\", shouted X.).",
        "prompt_hint": "Include both what happens AND what a character says (using quotation marks or Speaker: line).",
    },
    4: {
        "name": "Tier 4 · Vivid Detail & Prepositional Openers (Gr. 4 B3.1 / B3.2 / D2.3)",
        "rule": "Open with where/when (prepositional or adverbial phrase) and use specific, vivid action verbs—or write a 2-sentence beat.",
        "prompt_hint": "Start with where/when it happens (e.g. 'Beneath the...', 'Seconds before...') and use a vivid action verb.",
    },
    5: {
        "name": "Tier 5 · Graphic Novelist Mastery (Gr. 4 D1.4 / D2.5 / D2.6)",
        "rule": "Write 2–3 cohesive sentences weaving action, internal reaction/subplot, and punctuated dialogue, self-edited for conventions.",
        "prompt_hint": "Write 2 cohesive sentences combining action and punctuated dialogue to drive the chapter forward.",
    },
}


def update_from_session_deterministic(
    rc: dict[str, Any],
    writing_checks: list[dict[str, Any]],
    stats: dict[str, Any],
    had_spine: bool = False,
    had_revision: bool = False,
    had_inference: bool = False,
    had_synthesis: bool = False,
    words_studied: int = 0,
) -> None:
    """Applies conservative deterministic floor updates from objective session checks before specialist review."""
    ts = now_iso()[:10]
    sk = rc["skills"]

    attempts = stats.get("sentence_attempts") or 0
    rate = stats.get("complete_first_try_rate")
    if attempts >= 2 and rate is not None:
        cur = sk["B3.1_simple"]["level"]
        est = 3 if (rate >= 0.75 and attempts >= 3) else (2 if rate >= 0.45 else 1)
        if cur == 0 or est > cur:
            sk["B3.1_simple"]["level"] = est
            sk["B3.1_simple"]["updated"] = ts
        # Mirror Grade 2 sentence-type prerequisite cleanly (fast-tracks to Solid when complete sentences are strong!)
        if "G2_B3.1_sentence_types" in sk:
            g2_est = 3 if rate >= 0.72 else (2 if rate >= 0.45 else 1)
            if sk["G2_B3.1_sentence_types"]["level"] == 0 or g2_est > sk["G2_B3.1_sentence_types"]["level"]:
                sk["G2_B3.1_sentence_types"]["level"] = g2_est
                sk["G2_B3.1_sentence_types"]["updated"] = ts

        cap_miss = stats.get("missing_capital") or 0
        end_miss = stats.get("missing_end_punctuation") or 0
        mech_rate = max(0.0, 1.0 - (cap_miss + end_miss) / max(1, attempts * 2))
        m_est = 3 if (mech_rate >= 0.85 and attempts >= 3) else (2 if mech_rate >= 0.55 else 1)
        if sk["B3.3_mechanics"]["level"] == 0 or m_est > sk["B3.3_mechanics"]["level"]:
            sk["B3.3_mechanics"]["level"] = m_est
            sk["B3.3_mechanics"]["updated"] = ts
        if "G2_B3.3_caps_lists" in sk:
            g2_m = 3 if mech_rate >= 0.80 else (2 if mech_rate >= 0.50 else 1)
            if sk["G2_B3.3_caps_lists"]["level"] == 0 or g2_m > sk["G2_B3.3_caps_lists"]["level"]:
                sk["G2_B3.3_caps_lists"]["level"] = g2_m
                sk["G2_B3.3_caps_lists"]["updated"] = ts

    # Inspect verified sentences for compound, complex, grammar inflections, and dialogue punctuation
    complex_examples = []
    compound_examples = []
    dialogue_examples = []
    gram_clean = 0
    gram_total = 0
    for wc in writing_checks:
        txt = wc.get("text") or ""
        chk = wc.get("check") or {}
        sents_wc = chk.get("sentences") or []
        if any(s.get("complete") for s in sents_wc):
            gram_total += 1
            if not chk.get("grammar_fixes"):
                gram_clean += 1
        for s in sents_wc:
            if s.get("complete") and s.get("issue") == "none" and s.get("capital_ok") and s.get("end_ok"):
                ct = s.get("clause_type")
                st = s.get("text") or txt
                if ct == "complex" or re.search(r"\b(when|because|if|before|after|while|although|unless|since)\b", st, re.I):
                    complex_examples.append(st)
                elif ct == "compound" or re.search(r",\s*(but|so|and|or)\b|\b(but|so)\b", st, re.I):
                    compound_examples.append(st)
                if '"' in st and re.search(r'"[^"]+[,.!?]"', st):
                    dialogue_examples.append(st)

    if gram_total >= 2:
        g_rate = gram_clean / max(1, gram_total)
        g_est = 3 if (g_rate >= 0.85 and gram_total >= 3) else (2 if g_rate >= 0.5 else 1)
        if sk["B3.2_grammar"]["level"] == 0 or g_est > sk["B3.2_grammar"]["level"]:
            sk["B3.2_grammar"]["level"] = g_est
            sk["B3.2_grammar"]["updated"] = ts

    if compound_examples and sk["B3.1_compound"]["level"] < 2:
        sk["B3.1_compound"]["level"] = 3 if len(compound_examples) >= 3 else 2
        sk["B3.1_compound"]["evidence"] = compound_examples[-1][:140]
        sk["B3.1_compound"]["updated"] = ts

    if complex_examples and sk["B3.1_complex"]["level"] < 2:
        sk["B3.1_complex"]["level"] = 3 if len(complex_examples) >= 3 else 2
        sk["B3.1_complex"]["evidence"] = complex_examples[-1][:140]
        sk["B3.1_complex"]["updated"] = ts

    if dialogue_examples and sk["B3.3_dialogue"]["level"] < 2:
        sk["B3.3_dialogue"]["level"] = 3 if len(dialogue_examples) >= 2 else 2
        sk["B3.3_dialogue"]["evidence"] = dialogue_examples[-1][:140]
        sk["B3.3_dialogue"]["updated"] = ts

    if had_spine and sk["D1.2_4_architecture"]["level"] < 2:
        sk["D1.2_4_architecture"]["level"] = 2
        sk["D1.2_4_architecture"]["updated"] = ts

    if had_revision and sk["D2.5_6_revision"]["level"] < 2:
        sk["D2.5_6_revision"]["level"] = 2
        sk["D2.5_6_revision"]["updated"] = ts

    if had_inference and sk["C2.3_inference"]["level"] < 2:
        sk["C2.3_inference"]["level"] = 2
        sk["C2.3_inference"]["updated"] = ts

    if had_synthesis and sk["C2.2_4_synthesis"]["level"] < 3:
        sk["C2.2_4_synthesis"]["level"] = max(2, sk["C2.2_4_synthesis"]["level"])
        sk["C2.2_4_synthesis"]["updated"] = ts

    if words_studied > 0 and sk["B2.3_morphology"]["level"] < 2:
        sk["B2.3_morphology"]["level"] = 2
        sk["B2.3_morphology"]["updated"] = ts

    cpm = stats.get("typing_chars_per_min")
    if cpm and (stats.get("typed_chars") or 0) >= 60:
        k_est = 4 if cpm >= 140 else (3 if cpm >= 95 else (2 if cpm >= 55 else 1))
        if sk["D2.2_keyboarding"]["level"] == 0 or k_est > sk["D2.2_keyboarding"]["level"]:
            sk["D2.2_keyboarding"]["level"] = k_est
            sk["D2.2_keyboarding"]["evidence"] = f"{cpm} chars/min during composition"
            sk["D2.2_keyboarding"]["updated"] = ts

    rc["mastery_tier"] = compute_mastery_tier(rc)
    rc["updated"] = now_iso()


def merge_specialist_ratings(rc: dict[str, Any], ratings: list[dict[str, Any]], session_id: str) -> None:
    """Merges post-session specialist (gemini-4-carbon) ratings & quoted evidence into the longitudinal report card."""
    ts = now_iso()[:10]
    sk = rc["skills"]
    for item in ratings or []:
        if not isinstance(item, dict):
            continue
        sid = item.get("id")
        if sid not in sk:
            continue
        new_lvl = item.get("level")
        if not isinstance(new_lvl, int) or not (1 <= new_lvl <= 4):
            continue
        entry = sk[sid]
        old_lvl = entry.get("level", 0)
        entry["trend"] = "rising" if new_lvl > old_lvl else ("falling" if (old_lvl > 0 and new_lvl < old_lvl) else "steady")
        entry["level"] = new_lvl
        entry["attempts"] = entry.get("attempts", 0) + 1
        if item.get("evidence"):
            entry["evidence"] = str(item["evidence"])[:200]
        entry["updated"] = ts
        hist = entry.setdefault("history", [])
        hist.append({"date": ts, "session": session_id, "level": new_lvl})
        entry["history"] = hist[-20:]
    rc["mastery_tier"] = compute_mastery_tier(rc)
    rc["updated"] = now_iso()


def format_report_for_ui(
    rc: dict[str, Any],
    enrolled_grade: int = 3,
    rec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ensure_dict = rc if isinstance(rc, dict) and "skills" in rc else default_report_card()
    sk = ensure_dict["skills"]
    rows = []
    assessed = 0
    solid_or_above = 0
    for exp in ONTARIO_EXPECTATIONS:
        st = sk.get(exp["id"], {})
        lvl = st.get("level", 0)
        if lvl > 0:
            assessed += 1
        if lvl >= 3:
            solid_or_above += 1
        rows.append(
            {
                **exp,
                "level": lvl,
                "level_label": LEVEL_LABELS.get(lvl, "Not yet assessed"),
                "trend": st.get("trend", "new"),
                "evidence": st.get("evidence", ""),
                "updated": st.get("updated", ""),
                "history": st.get("history", []),
            }
        )
    tier = ensure_dict.get("mastery_tier") or compute_mastery_tier(ensure_dict)
    rec_ctx = rec if isinstance(rec, dict) else {"grade": enrolled_grade, "report_card": ensure_dict}
    placement = compute_adaptive_placement(rec_ctx, ensure_dict)
    return {
        "mastery_tier": tier,
        "tier_info": TIER_DESCRIPTIONS.get(tier, TIER_DESCRIPTIONS[1]),
        "assessed_count": assessed,
        "total_expectations": len(ONTARIO_EXPECTATIONS),
        "solid_count": solid_or_above,
        "placement": placement,
        "expectations": rows,
    }
