"""Keep the new screener's launches, state and output on its working branch."""
import json
import os
from pathlib import Path

VERSION = Path(__file__).resolve().parents[1] / "config/screener_version.json"


def target_branch():
    intended = json.loads(VERSION.read_text())["working_branch"]
    selected = os.environ.get("GITHUB_REF_NAME") or intended
    destination = os.environ.get("SCREENER_BRANCH") or selected
    if (os.environ.get("GITHUB_REF_TYPE", "branch") != "branch"
            or selected != intended or destination != intended):
        raise ValueError("Select the new screener branch: " + intended)
    return intended


if __name__ == "__main__":
    print("New Screener branch:", target_branch())
