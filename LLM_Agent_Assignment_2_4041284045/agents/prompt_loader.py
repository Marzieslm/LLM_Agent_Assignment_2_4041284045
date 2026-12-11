from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


def load_prompt(filename: str) -> str:
    """Read an agent's system message from the prompts/ folder."""
    return (PROMPTS_DIR / filename).read_text(encoding="utf-8").strip()
