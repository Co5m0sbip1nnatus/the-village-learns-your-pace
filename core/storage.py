"""Atomic JSON persistence for canonical state.

Every read and write under the data directory goes through this module.
No other module may open files in data/.
"""

import json
import os
from pathlib import Path

from core.schemas import AuditRecord, PlayerPracticeProfile, PlayerState, WorldState

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONTENT_DIR = REPO_ROOT / "content"
DEFAULT_DATA_DIR = REPO_ROOT / "data"


class Storage:
    def __init__(
        self,
        data_dir: Path | None = None,
        content_dir: Path | None = None,
    ):
        # Defaults resolve at call time so tests can repoint the module globals.
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
        self.content_dir = Path(content_dir) if content_dir is not None else DEFAULT_CONTENT_DIR

    @property
    def player_state_path(self) -> Path:
        return self.data_dir / "player_state.json"

    @property
    def world_state_path(self) -> Path:
        return self.data_dir / "world_state.json"

    @property
    def audit_log_path(self) -> Path:
        return self.data_dir / "audit_log.jsonl"

    # -- writes -------------------------------------------------------------

    def _write_atomic(self, path: Path, text: str) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)

    def save_player_state(self, state: PlayerState) -> None:
        self._write_atomic(self.player_state_path, state.model_dump_json(indent=2))

    def save_world_state(self, state: WorldState) -> None:
        self._write_atomic(self.world_state_path, state.model_dump_json(indent=2))

    def append_audit(self, record: AuditRecord) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with self.audit_log_path.open("a", encoding="utf-8") as f:
            f.write(record.model_dump_json() + "\n")

    # -- reads --------------------------------------------------------------

    def load_player_state(self) -> PlayerState:
        if not self.player_state_path.exists():
            return PlayerState()
        return PlayerState.model_validate_json(
            self.player_state_path.read_text(encoding="utf-8")
        )

    def load_world_state(self) -> WorldState:
        if not self.world_state_path.exists():
            return self.initial_world_state()
        return WorldState.model_validate_json(
            self.world_state_path.read_text(encoding="utf-8")
        )

    def initial_world_state(self) -> WorldState:
        return WorldState.model_validate_json(
            (self.content_dir / "world_initial.json").read_text(encoding="utf-8")
        )

    def load_demo_profiles(self) -> list[PlayerPracticeProfile]:
        raw = json.loads(
            (self.content_dir / "demo_profiles.json").read_text(encoding="utf-8")
        )
        return [PlayerPracticeProfile.model_validate(p) for p in raw["profiles"]]

    def read_audit_lines(self, limit: int = 50) -> list[str]:
        if not self.audit_log_path.exists():
            return []
        lines = self.audit_log_path.read_text(encoding="utf-8").strip().splitlines()
        return lines[-limit:]

    # -- reset --------------------------------------------------------------

    def reset(self) -> None:
        """Delete runtime state and re-seed the world from content (spec 5.1)."""
        for path in (self.player_state_path, self.world_state_path, self.audit_log_path):
            path.unlink(missing_ok=True)
        self.save_world_state(self.initial_world_state())
        self.save_player_state(PlayerState())
