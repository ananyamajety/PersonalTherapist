"""
store.py
--------
Simple JSON-file storage for users and session transcripts. No database
server required — fine for a demo / small deployment. Swap for a real DB
if this needs to scale.
"""

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, List

from config import Config


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class UserStore:
    """Maps a display name -> a stable user_id, so a returning visitor who
    types the same name keeps their session history."""

    def __init__(self, cfg: Config = Config):
        self.cfg = cfg
        os.makedirs(cfg.DATA_DIR, exist_ok=True)
        if not os.path.exists(cfg.USERS_FILE):
            self._write({})

    def _read(self) -> Dict:
        with open(self.cfg.USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write(self, data: Dict) -> None:
        with open(self.cfg.USERS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def get_or_create(self, display_name: str) -> Dict:
        users = self._read()
        key = display_name.strip().lower()

        if key in users:
            return users[key]

        user = {
            "user_id": str(uuid.uuid4()),
            "display_name": display_name.strip(),
            "created_at": _now(),
        }
        users[key] = user
        self._write(users)
        return user

    def all_users(self) -> List[Dict]:
        return list(self._read().values())


class SessionStore:
    """Persists a friendly, human-readable transcript per assessment
    session, independent of the LangGraph checkpointer (which holds the
    graph's own execution state)."""

    def __init__(self, cfg: Config = Config):
        self.cfg = cfg
        os.makedirs(cfg.SESSIONS_DIR, exist_ok=True)

    def _path(self, session_id: str) -> str:
        return os.path.join(self.cfg.SESSIONS_DIR, f"{session_id}.json")

    def create(self, session_id: str, user_id: str, display_name: str) -> Dict:
        record = {
            "session_id": session_id,
            "user_id": user_id,
            "display_name": display_name,
            "started_at": _now(),
            "completed_at": None,
            "turns": [],           # [{question, answer}]
            "verdict": None,
            "supportive_message": None,
        }
        self._save(record)
        return record

    def add_turn(self, session_id: str, question: str, answer: str) -> None:
        record = self.get(session_id)
        record["turns"].append({"question": question, "answer": answer})
        self._save(record)

    def complete(self, session_id: str, verdict: str, supportive_message: str) -> None:
        record = self.get(session_id)
        record["verdict"] = verdict
        record["supportive_message"] = supportive_message
        record["completed_at"] = _now()
        self._save(record)

    def get(self, session_id: str) -> Optional[Dict]:
        path = self._path(session_id)
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save(self, record: Dict) -> None:
        with open(self._path(record["session_id"]), "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)

    def all_sessions(self) -> List[Dict]:
        sessions = []
        for fname in sorted(os.listdir(self.cfg.SESSIONS_DIR), reverse=True):
            if fname.endswith(".json"):
                with open(os.path.join(self.cfg.SESSIONS_DIR, fname), "r", encoding="utf-8") as f:
                    sessions.append(json.load(f))
        return sessions

    def for_user(self, user_id: str) -> List[Dict]:
        return [s for s in self.all_sessions() if s["user_id"] == user_id]
