"""Reserve Gemini attempts before requests across stages of one saved run."""
import fcntl
import json
import os
from pathlib import Path
import tempfile


class GeminiRequestBudget:
    def __init__(self, path, limit, run_id, cutoff):
        if type(limit) is not int or not 1 <= limit <= 32:
            raise ValueError("Gemini request budget must be between 1 and 32")
        if not isinstance(run_id, str) or not run_id or not isinstance(cutoff, str) or not cutoff:
            raise ValueError("Gemini budget requires the saved run and cutoff")
        self.path, self.limit = Path(path), limit
        self.run_id, self.cutoff = run_id, cutoff

    def _state(self):
        if not self.path.exists():
            return dict(version=1, run_id=self.run_id, cutoff=self.cutoff,
                        limit=self.limit, requests=0)
        try:
            state = json.loads(self.path.read_text())
            valid = (state.get("version") == 1 and state.get("run_id") == self.run_id
                     and state.get("cutoff") == self.cutoff
                     and type(state.get("requests")) is int and state["requests"] >= 0
                     and type(state.get("limit")) is int and 1 <= state["limit"] <= 32)
        except (OSError, ValueError, AttributeError):
            valid = False
        if not valid:
            raise ValueError("Gemini request ledger does not match this saved run")
        return state

    def _access(self, reserve):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.with_suffix(self.path.suffix + ".lock").open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            state = self._state()
            if not reserve:
                return state["requests"]
            if state["requests"] >= min(self.limit, state["limit"]):
                return False
            state["requests"] += 1
            descriptor, temporary = tempfile.mkstemp(prefix=self.path.name, dir=self.path.parent)
            try:
                with os.fdopen(descriptor, "w") as output:
                    json.dump(state, output, sort_keys=True)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(temporary, self.path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
            return True

    def reserve(self):
        return self._access(True)

    def used(self):
        return self._access(False)
