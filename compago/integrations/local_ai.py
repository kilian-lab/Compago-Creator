"""Lokale KI über Ollama (Phase 57, 07.12.2026: "can u use local models?" – "yes").

Ollama (ollama.com) runs open models on the creator's own PC and listens on localhost:11434.
Nothing leaves the PC and nothing costs money; the drafts are weaker than Claude's. Compago
only talks to that local server: list the models, load one (pull) and ask it (chat).
No Qt here (runs in a worker thread).
"""

import json
import re
import urllib.error
import urllib.request

from ..i18n import tr

BASE = "http://127.0.0.1:11434"
DEFAULT_MODEL = "llama3.1:8b"          # about 4.9 GB, runs well on an 8 GB graphics card
DEFAULT_SIZE = "4,9 GB"


class LocalError(Exception):
    """A readable reason (shown in the page)."""


def _open(path, body=None, timeout=5):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)          # noqa: S310 (fixed local address)


def models(opener=_open):
    """Installed model names, or None when Ollama is not running."""
    try:
        with opener("/api/tags") as answer:
            return [m["name"] for m in json.load(answer).get("models", [])]
    except (OSError, ValueError):
        return None


def chat(system, prompt, model, opener=_open):
    """The model's answer text. Raises LocalError."""
    body = {"model": model, "stream": False, "options": {"temperature": 0.8},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    try:
        with opener("/api/chat", body, timeout=600) as answer:        # the first answer loads the model
            text = json.load(answer).get("message", {}).get("content", "")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise LocalError(tr("Das Modell „{model}“ ist nicht geladen. Unter „Lokale KI einrichten …“ "
                                "laden.").format(model=model)) from None
        raise LocalError(tr("Ollama meldet einen Fehler ({code}).").format(code=error.code)) from None
    except (OSError, ValueError):
        raise LocalError(tr("Ollama läuft nicht. Bitte Ollama starten (es sitzt nach der Installation "
                            "unten rechts in der Taskleiste).")) from None
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()   # some models think out loud


def clean(text):
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()   # some models think out loud


def chat_messages(messages, model, tools=None, opener=_open):
    """One step of a chat with tools (v0.63): the model's message dict (content, maybe tool_calls).
    Raises LocalError."""
    body = {"model": model, "stream": False, "messages": messages, "options": {"temperature": 0.3}}
    if tools:
        body["tools"] = tools
    try:
        with opener("/api/chat", body, timeout=600) as answer:
            return json.load(answer).get("message", {}) or {}
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise LocalError(tr("Das Modell „{model}“ ist nicht geladen. Unter „Lokale KI einrichten …“ "
                                "laden.").format(model=model)) from None
        if error.code == 400:
            raise LocalError(tr("Dieses lokale Modell kann keine Werkzeuge benutzen. Für den Chat ein Modell "
                                "wie llama3.1 oder qwen2.5 laden.")) from None
        raise LocalError(tr("Ollama meldet einen Fehler ({code}).").format(code=error.code)) from None
    except (OSError, ValueError):
        raise LocalError(tr("Ollama läuft nicht. Bitte Ollama starten (es sitzt nach der Installation "
                            "unten rechts in der Taskleiste).")) from None


def pull(model, progress=None, opener=_open):
    """Download a model; progress(done_fraction) is called while it loads. Raises LocalError."""
    try:
        with opener("/api/pull", {"model": model, "stream": True}, timeout=3600) as answer:
            for line in answer:
                step = json.loads(line or b"{}")
                if step.get("error"):
                    raise LocalError(tr("Laden hat nicht geklappt: {why}").format(why=step["error"]))
                if progress and step.get("total"):
                    progress(step.get("completed", 0) / step["total"])
    except (OSError, ValueError):
        raise LocalError(tr("Ollama läuft nicht. Bitte Ollama starten (es sitzt nach der Installation "
                            "unten rechts in der Taskleiste).")) from None
