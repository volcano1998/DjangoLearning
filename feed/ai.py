"""Thin wrapper around OpenRouter (OpenAI-compatible API). The key stays server-side."""
import json
import re

from django.conf import settings
from openai import OpenAI


class AIError(Exception):
    pass


def _client():
    if not settings.OPENROUTER_API_KEY:
        raise AIError('OPENROUTER_API_KEY is not set in .env')
    return OpenAI(base_url='https://openrouter.ai/api/v1', api_key=settings.OPENROUTER_API_KEY)


def stream_answer(card, question):
    """Yield text chunks answering a question about a card."""
    context = (f'Card title: {card.title}\nBody: {card.body}\n'
               f'Code:\n{card.code}\nExplanation: {card.explanation}')
    messages = [
        {'role': 'system', 'content':
            'You are a friendly, concise Django tutor for a complete beginner who is '
            'learning the structure and core concepts of Django step by step. Use plain '
            'language, define jargon, give a tiny example when useful, and explain WHY. '
            'Keep answers under 150 words unless asked for more.'},
        {'role': 'user', 'content': f'{context}\n\nMy question: {question}'},
    ]
    try:
        stream = _client().chat.completions.create(
            model=settings.AI_MODEL, messages=messages, stream=True)
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
    except AIError:
        raise
    except Exception as e:  # network, auth, bad model id...
        raise AIError(str(e)) from e


GEN_PROMPT = """Create {n} bite-size Django learning cards about: {topic}

Return ONLY a JSON array. Each item has:
- "kind": "concept" | "quiz" | "bug"
- "title": short string
- "body": 1-3 sentences (the question for quiz/bug)
- "code": optional code/traceback string ("" if none)
- "choices": list of 3-4 strings (quiz/bug only, else [])
- "answer": index of the correct choice (quiz/bug only, else null)
- "explanation": 1-3 sentences on why
Mix kinds. Be technically accurate for current Django."""


def generate_cards(topic, n=8):
    try:
        resp = _client().chat.completions.create(
            model=settings.AI_MODEL,
            messages=[{'role': 'user', 'content': GEN_PROMPT.format(n=n, topic=topic)}])
        text = resp.choices[0].message.content or ''
    except AIError:
        raise
    except Exception as e:
        raise AIError(str(e)) from e
    m = re.search(r'\[.*\]', text, re.S)
    if not m:
        raise AIError('Model did not return a JSON array')
    try:
        items = json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise AIError(f'Bad JSON from model: {e}') from e
    return items
