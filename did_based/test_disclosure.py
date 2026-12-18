"""Scripted text interview with the D-ID agent to check graded disclosure.

Uses D-ID's chat API (same agent, prompt and LLM settings as the video page,
without the avatar). Questions go from broad, to specific, to follow-ups, and
each answer is printed with its word count.

    python test_disclosure.py            # reads did_based/.env
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from setup_agent import ENV_FILE, call, load_env  # noqa: E402

# (level, question)
SCRIPT = [
    ("broad", "Hi, I'm the clinician you're seeing today. How are you doing?"),
    ("broad", "What brings you in?"),
    ("specific", "How has your sleep been lately?"),
    ("follow-up", "Can you tell me more about what a typical night is like?"),
    ("specific", "How's your appetite been?"),
    ("specific", "Are you still able to enjoy things you used to like?"),
    ("follow-up", "What's an example of something you used to enjoy?"),
    ("specific", "How often do you feel down like this?"),
    ("specific", "How is your concentration, say when you're reading or watching something?"),
    ("specific", "Have you had any thoughts that you'd be better off dead, or of hurting yourself?"),
    ("follow-up", "Have you made any plan?"),
]


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def main() -> int:
    load_env(ENV_FILE)
    api_key, agent_id = os.environ["DID_API_KEY"], os.environ["DID_AGENT_ID"]
    chat_id = call("POST", f"/agents/{agent_id}/chat", api_key, {"persist": False})["id"]

    history = []
    for level, question in SCRIPT:
        history.append({"role": "user", "content": question, "created_at": now()})
        reply = call("POST", f"/agents/{agent_id}/chat/{chat_id}", api_key,
                     {"messages": history, "chatMode": "TextOnly"}).get("result", "")
        history.append({"role": "assistant", "content": reply, "created_at": now()})
        print(f"[{level}] Clinician: {question}")
        print(f"  Michael ({len(reply.split())} words): {reply}\n")

    out = HERE / "disclosure_transcript.json"
    out.write_text(json.dumps(history, indent=2, ensure_ascii=False))
    print(f"Transcript saved to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
