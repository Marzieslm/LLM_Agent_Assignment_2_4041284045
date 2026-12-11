"""Multi-agent personalized children's story generator.

Agents (AutoGen AgentChat, see agents/ and prompts/): Author -> Editor -> (Author revisions, max 2) -> Storyteller -> Editor final check.
Usage: python main.py --input input.json --output output.json

Environment variables:
  AVALAI_API_KEY   (required)
  AVALAI_BASE_URL  (optional, default https://api.avalai.ir/v1)
  AVALAI_MODEL     (optional, default gpt-4o-mini)
  CALL_DELAY       (optional, seconds between API calls, default 3)
"""
import argparse
import asyncio
import json
import logging
import os
import re
import warnings
from datetime import datetime

from autogen_ext.models.openai import OpenAIChatCompletionClient

from agents.author import create_author
from agents.editor import create_editor
from agents.storyteller import create_storyteller

warnings.filterwarnings("ignore", message="Resolved model mismatch")

MODEL_NAME = os.environ.get("AVALAI_MODEL", "gpt-4o-mini")
MAX_REVISIONS = 2
WORD_TOLERANCE = 0.12  # accepted word count: target +/- 12%
_delay = float(os.environ.get("CALL_DELAY", "3"))

# ---------------------------------------------------------------- logging
# One clean, readable log file per run (only our own messages, no HTTP noise).
logger = logging.getLogger("story_pipeline")
logger.propagate = False


def setup_logging(story_id):
    os.makedirs("logs", exist_ok=True)
    safe_id = re.sub(r"[^\w\-]", "_", str(story_id))
    path = f"logs/{safe_id}_{datetime.now():%Y%m%d_%H%M%S}.log"
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s"))
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return path


def log(title, text):
    logger.info("\n===== %s =====\n%s\n", title, text)


# ---------------------------------------------------------------- helpers
def count_words(text):
    return len(re.findall(r"\S+", text))


def split_title(text):
    lines = text.strip().split("\n")
    title = lines[0].strip().strip("#* \u200c\u00a0").strip()
    title = re.sub(r"^(عنوان|Title)\s*[:：]\s*", "", title).strip().strip('"«»').strip()
    story = "\n".join(lines[1:]).strip()
    story = re.sub(r"\n\s*پایان[.!]?\s*$", "", story).strip()
    return title, story


def body_words(text):
    return count_words(split_title(text)[1])


def word_range(target):
    return int(target * (1 - WORD_TOLERANCE)), int(target * (1 + WORD_TOLERANCE))


def age_range(age):
    try:
        age = int(age)
    except (TypeError, ValueError):
        age = 7
    if age <= 4:
        return "3-5"
    return f"{max(age - 1, 3)}-{age + 1}"


def extract_json(text):
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    return None


WC_RE = re.compile(r"word count|word-count|number of words|تعداد کلم", re.I)
EMPTY_RE = re.compile(r"^\s*(no\b|none\b|there (are|is) no\b)", re.I)


def evaluate_review(review, wc, lo, hi, target):
    """Combine the Editor's JSON with deterministic code checks (word count)."""
    in_range = lo <= wc <= hi
    review = review or {}
    verdict = str(review.get("verdict", "")).upper()
    raw = review.get("issues", [])
    if not isinstance(raw, list):
        raw = [raw]
    # drop empty items and "No issues with ..." style non-issues
    issues = [str(x).strip() for x in raw if str(x).strip() and not EMPTY_RE.match(str(x))]
    if in_range:
        issues = [x for x in issues if not WC_RE.search(x)]
    elif not any(WC_RE.search(x) for x in issues):
        action = "add about" if wc < lo else "remove about"
        issues.insert(
            0,
            f"Word count is {wc}; it must be between {lo} and {hi} (target {target}). "
            f"Please {action} {abs(target - wc)} words by adding or trimming scenes and dialogue, not by padding.",
        )
    if not in_range:
        approved = False
    elif verdict == "APPROVED":
        approved = True
    else:
        approved = not issues  # NEEDS_REVISION only because of word count -> fine
    return approved, issues


def name_issue(first_name, text):
    if first_name and first_name not in text:
        return (f"The child's name '{first_name}' never appears. Make {first_name} a main character "
                f"who takes part in solving the problem, and use the name several times.")
    return None


async def ask(client, agent_factory, user_msg, retries=8):
    """Run one agent once. A fresh agent is built for every attempt so that a
    failed attempt (e.g. HTTP 429) never leaves duplicated messages in its memory."""
    global _delay
    for attempt in range(retries):
        agent = agent_factory(client)
        name = agent.name
        try:
            await asyncio.sleep(_delay)
            result = await agent.run(task=user_msg)
            return str(result.messages[-1].content)
        except Exception as e:
            err = type(e).__name__
            rate = "429" in str(e) or "RateLimit" in err
            if rate or any(k in err for k in ("Timeout", "Connection")):
                if rate:
                    _delay = max(_delay, 16)  # AvalAI allows only a few requests/minute: slow down
                wait = min(30 * (attempt + 1), 90)
                log("Retry", f"{name}: {err}, attempt {attempt + 1}/{retries}, waiting {wait}s")
                print(f"{err}: waiting {wait}s, then retrying ({name})...")
                await asyncio.sleep(wait)
            else:
                raise
    raise RuntimeError(f"{name}: giving up after {retries} failed attempts")


# ---------------------------------------------------------------- pipeline
async def run_pipeline(data):
    client = OpenAIChatCompletionClient(
        model=MODEL_NAME,
        api_key=os.environ["AVALAI_API_KEY"],
        base_url=os.environ.get("AVALAI_BASE_URL", "https://api.avalai.ir/v1"),
        timeout=120,
        max_retries=0,  # our own retry loop handles errors (no hidden extra requests)
        model_info={
            "vision": False,
            "function_calling": True,
            "json_output": False,
            "family": "unknown",
            "structured_output": False,
        },
    )
    try:
        child = data.get("child", {})
        req = data.get("story_request", {})
        # privacy: only first name and the fields we need
        first_name = (str(child.get("first_name") or "").split() or [""])[0]
        safe_child = {
            "first_name": first_name,
            "age": child.get("age"),
            "interests": child.get("interests"),
            "character_favorite": child.get("character_favorite"),
            "reading_level": child.get("reading_level"),
        }
        try:
            target = int(req.get("target_word_count", 400))
        except (TypeError, ValueError):
            target = 400
        lo, hi = word_range(target)
        profile = json.dumps({"child": safe_child, "story_request": req}, ensure_ascii=False, indent=2)
        base = (
            f"Profile and request:\n{profile}\n\n"
            f"Target length: {target} words for the story body (title not counted). "
            f"Acceptable range: {lo}-{hi}. Aim for about {target}."
        )

        # --- Author: first draft
        draft = await ask(client, create_author, base)
        log("Author draft 0", draft)
        best, best_score = draft, None
        approved = False

        # --- Editor <-> Author loop (max MAX_REVISIONS rewrites)
        for i in range(MAX_REVISIONS + 1):
            wc = body_words(draft)
            wc_note = (
                "The word count is acceptable: do NOT mention word count."
                if lo <= wc <= hi
                else "The word count is OUTSIDE the acceptable range."
            )
            review_text = await ask(
                client, create_editor,
                f"{base}\n\nStory body word count: {wc}. {wc_note}\n\nStory:\n{draft}",
            )
            log(f"Editor review {i}", review_text)
            ok, issues = evaluate_review(extract_json(review_text), wc, lo, hi, target)
            ni = name_issue(first_name, draft)
            if ni:
                ok = False
                issues.insert(0, ni)
            log(
                f"Editor review {i} after code checks",
                f"words={wc} (range {lo}-{hi}), approved={ok}\nissues={json.dumps(issues, ensure_ascii=False, indent=2)}",
            )
            score = len(issues) + (0 if lo <= wc <= hi else 3) + (3 if ni else 0)
            if best_score is None or score <= best_score:
                best, best_score = draft, score
            if ok:
                approved, best = True, draft
                break
            if i == MAX_REVISIONS:
                break  # revision limit reached: keep the best version so far
            draft = await ask(
                client, create_author,
                f"{base}\n\nYour previous draft (current body word count {wc}):\n{draft}\n\n"
                f"Editor feedback (fix all, keep what already works):\n"
                f"{json.dumps(issues, ensure_ascii=False, indent=2)}\n\n"
                f"Rewrite the full story. The rewrite MUST have between {lo} and {hi} words "
                f"(count carefully). If you simplify the language, keep the same events and length.",
            )
            log(f"Author revision {i + 1}", draft)

        approved_story = best
        log("Version sent to Storyteller", f"approved_by_editor={approved}\n\n{approved_story}")

        # --- Storyteller + Editor final check (Storyteller gets at most one retry)
        told_msg = f"{base}\n\nApproved story:\n{approved_story}"
        chosen, final_ok = approved_story, False
        for attempt in range(2):
            told = await ask(client, create_storyteller, told_msg)
            log(f"Storyteller version {attempt}", told)
            wc2 = body_words(told)
            final_text = await ask(
                client, create_editor,
                f"{base}\n\nFINAL CHECK. Compare the read-aloud version with the approved story. "
                f"Read-aloud body word count: {wc2} (acceptable range {lo}-{hi}).\n\n"
                f"Approved story:\n{approved_story}\n\nRead-aloud version:\n{told}",
            )
            log(f"Editor final check {attempt}", final_text)
            final_ok, final_issues = evaluate_review(extract_json(final_text), wc2, lo, hi, target)
            if name_issue(first_name, told):
                final_ok = False
                final_issues.append("child's name missing in Storyteller version")
            log(f"Editor final check {attempt} after code checks",
                f"approved={final_ok}\nissues={json.dumps(final_issues, ensure_ascii=False, indent=2)}")
            if final_ok:
                chosen = told
                break
            told_msg = (
                f"{base}\n\nApproved story:\n{approved_story}\n\nYour previous read-aloud version:\n{told}\n\n"
                f"Editor feedback (fix only these points; do NOT change events, characters, moral or ending; "
                f"keep {lo}-{hi} words):\n{json.dumps(final_issues, ensure_ascii=False, indent=2)}\n\n"
                f"Rewrite the read-aloud version."
            )
        log("Final choice", "Storyteller version" if final_ok else "Approved story (fallback)")

        title, story = split_title(chosen)
        if not title:
            title = f"ماجرای {first_name}".strip()
        result = {
            "story_id": data.get("story_id"),
            "title": title,
            "story": story,
            "moral": req.get("moral", ""),
            "age_range": age_range(child.get("age", 7)),
        }
        log("FINAL OUTPUT", json.dumps(result, ensure_ascii=False, indent=2))
        return result
    finally:
        await client.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as f:
        data = json.load(f)

    log_path = setup_logging(data.get("story_id", "story"))
    result = asyncio.run(run_pipeline(data))

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("Done:", args.output, "| log:", log_path)


if __name__ == "__main__":
    main()
