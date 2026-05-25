"""
asset_manager.py
=================
Holds all file-path assignments: cue media, SFX audio, background video.
Persists to / restores from a JSON sidecar file so you don't re-assign
every session.
"""

import json
import os


SAVE_FILE = os.path.join(os.path.dirname(__file__), ".asset_cache.json")


class AssetManager:
    def __init__(self):
        self.cues: dict[str, dict] = {}   # cue_id -> {file, file_type}
        self.sfx:  dict[str, str]  = {}   # sfx_name -> file_path
        self.bg_video: str | None  = None
        self._load()

    # ------------------------------------------------------------------ API
    def set_cue(self, cue_id: str, path: str, file_type: str):
        self.cues[cue_id] = {"file": path, "file_type": file_type}
        self._save()

    def set_sfx(self, name: str, path: str):
        self.sfx[name] = path
        self._save()

    def set_bg(self, path: str):
        self.bg_video = path
        self._save()

    def get_cue(self, cue_id: str) -> dict | None:
        return self.cues.get(cue_id)

    def get_sfx(self, name: str) -> str | None:
        return self.sfx.get(name)

    def all_cues_assigned(self, cue_ids: list[str]) -> bool:
        return all(self.cues.get(c) for c in cue_ids)

    # ------------------------------------------------------------------ persist
    def _save(self):
        try:
            data = {"cues": self.cues, "sfx": self.sfx, "bg_video": self.bg_video}
            with open(SAVE_FILE, "w") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def _load(self):
        if not os.path.exists(SAVE_FILE):
            return
        try:
            with open(SAVE_FILE) as f:
                data = json.load(f)
            self.cues     = data.get("cues", {})
            self.sfx      = data.get("sfx", {})
            self.bg_video = data.get("bg_video")
        except Exception:
            pass
