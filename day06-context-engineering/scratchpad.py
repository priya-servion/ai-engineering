"""Agent scratchpad: a markdown file where the agent keeps notes for the session.

Like in the video, it holds user preferences and completed tasks. The notes
live outside the context window and the agent reads them with a tool when it
needs them, so they survive even after the chat history gets summarized.
"""
from datetime import datetime
from pathlib import Path

ALLOWED_PREFERENCES = {"destination", "budget", "dates", "travellers", "interests"}


class Scratchpad:
    def __init__(self, path, known_destinations=()):
        self.path = Path(path)
        self.known_destinations = [d.lower() for d in known_destinations]
        self.preferences = {}
        self.tasks = []

    def update_preference(self, key, value):
        key = key.strip().lower()
        # Validate before anything goes into the agent's context (context poisoning)
        if key not in ALLOWED_PREFERENCES:
            return f"Rejected: '{key}' is not a supported preference ({', '.join(sorted(ALLOWED_PREFERENCES))})."
        if key == "destination" and not any(d in value.lower() for d in self.known_destinations):
            return f"Rejected: we have no travel guide for '{value}'. Ask the user to pick a destination we cover."
        self.preferences[key] = (value, self._now())
        self.save()
        return f"Saved {key} = {value}"

    def log_task(self, task):
        self.tasks.append((task, self._now()))
        self.save()
        return f"Logged task: {task}"

    def read(self):
        return self.render() if (self.preferences or self.tasks) else "The scratchpad is empty."

    def render(self):
        lines = ["# Agent Scratchpad", "", "## User Preferences"]
        lines += [f"- {k}: {v} (updated {t})" for k, (v, t) in self.preferences.items()] or ["- none yet"]
        lines += ["", "## Completed Tasks"]
        lines += [f"- {t}: {task}" for task, t in self.tasks] or ["- none yet"]
        return "\n".join(lines) + "\n"

    def save(self):
        self.path.write_text(self.render(), encoding="utf-8")

    @staticmethod
    def _now():
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
