"""Turns a cycle's raw free-text answers into themes, sentiment, and flagged
comments using Claude. Deterministic parts (score averages, trend, tally)
are computed in SQL in queries.py -- this module only handles the
qualitative side."""

import json

import anthropic
import streamlit as st

from . import queries

MODEL = "claude-sonnet-5"

SYSTEM_PROMPT = """You are analyzing an anonymous internal employee satisfaction \
survey for a car dealership. You will be given every free-text answer submitted \
this cycle for one store, grouped by department. Your job:

1. Cluster the comments into 4-8 recurring themes (e.g. "pay and compensation", \
"scheduling", "management communication", "tools and training", "team culture").
2. For each theme, count how many distinct comments touch it and classify overall \
sentiment as "positive", "mixed", or "negative".
3. Flag up to 5 individual comments that deserve leadership's direct attention: \
unusually specific and actionable feedback, sharp outliers, or anything touching \
safety, harassment, discrimination, or similar urgent concerns. Always surface a \
safety/harassment/discrimination comment if one exists, regardless of theme volume.
4. Write a short prose summary (3-5 sentences) of the cycle's overall tone and the \
one or two things most worth leadership acting on.

Respond ONLY with JSON matching this shape, no other text:
{
  "themes": [{"name": str, "count": int, "sentiment": "positive"|"mixed"|"negative"}],
  "flagged": [{"quote": str, "department": str, "reason": str}],
  "summary": str
}

Never include anything that could identify an individual employee. Do not invent \
comments that were not provided."""


def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=st.secrets["anthropic"]["api_key"])


def generate_synopsis(cycle_id: int, store: str, cycle_label: str) -> dict:
    df = queries.get_open_text(cycle_id, store)
    if df.empty:
        raise ValueError("No responses to summarize for this cycle and store yet.")

    lines = []
    for _, row in df.iterrows():
        dept = queries.DEPARTMENT_LABELS.get(row["DEPARTMENT"], row["DEPARTMENT"])
        for col, question in [
            ("Q1_REASON", "Why they rated buying-experience the way they did"),
            ("Q1_IMPROVE", "What would raise the buying-experience score"),
            ("Q2_REASON", "Why they rated great-place-to-work the way they did"),
            ("Q2_IMPROVE", "What would improve their work experience"),
            ("Q3_REASON", "Why they would/would not service here"),
            ("Q3_IMPROVE", "Service improvements suggested"),
            ("Q4_REASON", "Why they rated overall satisfaction the way they did"),
            ("Q4_IMPROVE", "What would raise overall satisfaction"),
        ]:
            text = row.get(col)
            if isinstance(text, str) and text.strip():
                lines.append(f"[{dept}] {question}: {text.strip()}")

    user_content = (
        f"Store: {queries.STORE_LABELS.get(store, store)}\n"
        f"Cycle: {cycle_label}\n"
        f"Total responses: {len(df)}\n\n"
        + "\n".join(lines)
    )

    message = _client().messages.create(
        model=MODEL,
        max_tokens=2000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
    )
    raw = message.content[0].text
    parsed = json.loads(raw)

    queries.save_synopsis(
        cycle_id,
        store,
        json.dumps(parsed.get("themes", [])),
        json.dumps(parsed.get("flagged", [])),
        parsed.get("summary", ""),
    )
    return parsed
