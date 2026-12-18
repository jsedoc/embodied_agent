"""Create (or update) the D-ID agent for the standardized-patient study.

The persona prompt is read from ../nuance_based/agent_config.json, so the
Nuance and D-ID avatars always run the same patient ("Jordan").

Reads from the environment or did_based/.env (gitignored):
    DID_API_KEY        - D-ID API key (Studio -> API key), sent as "Basic <key>"
    DID_AGENT_ID       - optional; if set, that agent is updated instead of a new one
    DID_PRESENTER_ID   - optional; default v2_public_Amber@0zSz8kflCN
    DID_VOICE_ID       - optional; default en-US-JennyMultilingualV2Neural
    DID_LLM_MODEL      - optional; default gpt-4.1-mini
    DID_ALLOWED_DOMAIN - optional; default https://avatar-2.chateval.org
    DID_PROMPT_SOURCE  - optional; agent_config.json to read the prompt from

On success it writes DID_AGENT_ID and DID_CLIENT_KEY back into did_based/.env.

Usage:
    python setup_agent.py [--dry-run] [--new-client-key]
"""
import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"
# DID_PROMPT_SOURCE lets the admin page (~/nuance-avatar/admin) point this at the
# live config that avatar-1 also uses, so both avatars run the same prompt.
# Resolved when used (after .env is loaded), so the setting works from .env as
# well as from the shell; "~" is expanded because .env values aren't shell-expanded.
DEFAULT_PROMPT_SOURCE = HERE.parent / "nuance_based" / "agent_config.json"


def prompt_source() -> Path:
    value = os.getenv("DID_PROMPT_SOURCE")
    return Path(value).expanduser() if value else DEFAULT_PROMPT_SOURCE
API = "https://api.d-id.com"


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def save_env(path: Path, updates: dict) -> None:
    lines = path.read_text().splitlines() if path.exists() else []
    seen = set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in updates:
            lines[i] = f"{key}={updates[key]}"
            seen.add(key)
    lines += [f"{k}={v}" for k, v in updates.items() if k not in seen]
    path.write_text("\n".join(lines) + "\n")
    path.chmod(0o600)


def auth_header(api_key: str) -> str:
    # D-ID keys are "user:password"; the API wants them base64-encoded.
    # A key that is already base64 (no ':') is passed through unchanged.
    if ":" in api_key:
        api_key = base64.b64encode(api_key.encode()).decode()
    return f"Basic {api_key}"


def call(method: str, path: str, api_key: str, body=None) -> dict:
    req = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": auth_header(api_key),
                 "Content-Type": "application/json",
                 "Accept": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            text = resp.read().decode()
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {path} -> HTTP {e.code}: {e.read().decode('utf-8', 'replace')}")
    return json.loads(text) if text else {}


# Overrides for D-ID Studio's prompt defaults so the agent presents as severely
# depressed rather than as a friendly assistant:
# - personality: low energy, flat, sparse speech (but still answers what is asked)
# - topics_to_avoid: Studio's customer-service list could block clinical questions
# - max_response_length (words): Studio's 135 let her ramble; the patient prompt
#   targets <15 words, follow-ups <30
# - expression_prompt off: otherwise each reply is tagged with a sentiment that
#   drives the face, and the LLM picks friendly/upbeat ones
# - default_speech_rules on: short spoken sentences, no lists
PROMPT_CUSTOMIZATION = {
    "personality": "Severely depressed: low energy, flat and monotone, slow to answer, "
                   "says as little as possible, never cheerful or enthusiastic, no "
                   "exclamation marks. Answers only the question asked, one thing at "
                   "a time, and never volunteers other symptoms or details.",
    "topics_to_avoid": [],
    "max_response_length": 25,
    "expression_prompt": False,
    "default_speech_rules": True,
}

# ElevenLabs voice settings for a flatter, slower delivery:
# rate 0.85 (slower than normal; valid 0.7-1.2), higher stability = less
# emotional variation (monotone), style 0 = no exaggeration of the voice's style.
VOICE_CONFIG_ELEVENLABS = {"rate": "0.85", "stability": 0.8, "style": "0"}
# Presenter fields an update may send back (GET also returns read-only ones
# such as idle_video, thumbnail and sentiments, which a PATCH rejects).
PRESENTER_WRITABLE = ("type", "presenter_id", "voice", "background", "view_mode", "video_config")


def agent_body() -> dict:
    source = prompt_source()
    print(f"Prompt source: {source}", file=sys.stderr)
    prompt = json.loads(source.read_text(encoding="utf-8"))["personality"]["system_prompt"]
    return {
        "preview_name": "Jordan (standardized patient)",
        "presenter": {
            "type": "clip",
            "presenter_id": os.getenv("DID_PRESENTER_ID", "v2_public_Amber@0zSz8kflCN"),
            "voice": {"type": "microsoft",
                      "voice_id": os.getenv("DID_VOICE_ID", "en-US-JennyMultilingualV2Neural")},
        },
        "llm": {
            "provider": "openai",
            "model": os.getenv("DID_LLM_MODEL", "gpt-4.1-mini"),
            "template": "assistant",  # no knowledge base; persona prompt only
            "instructions": prompt,
            "prompt_customization": dict(PROMPT_CUSTOMIZATION),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="print the agent body and exit")
    parser.add_argument("--new-client-key", action="store_true",
                        help="mint a fresh client key even if one is already saved")
    args = parser.parse_args()
    load_env(ENV_FILE)

    body = agent_body()
    if args.dry_run:
        print(json.dumps(body, indent=2, ensure_ascii=False))
        return 0

    api_key = os.getenv("DID_API_KEY")
    if not api_key:
        sys.exit("DID_API_KEY is not set (put it in did_based/.env).")

    agent_id = os.getenv("DID_AGENT_ID")
    if agent_id:
        # Existing agent (e.g. made in D-ID Studio): keep its voice and LLM
        # provider; update the prompt, prompt settings and voice delivery, and
        # the avatar if DID_PRESENTER_ID is set in .env.
        current = call("GET", f"/agents/{agent_id}", api_key)
        llm = current["llm"]
        llm["instructions"] = body["llm"]["instructions"]
        llm.setdefault("prompt_customization", {}).update(PROMPT_CUSTOMIZATION)
        update = {"llm": llm}
        presenter = current.get("presenter", {})
        changed = []
        voice = presenter.get("voice") or {}
        if voice.get("type") == "elevenlabs":
            voice.setdefault("voice_config", {}).update(VOICE_CONFIG_ELEVENLABS)
            changed.append("voice")
        wanted = os.getenv("DID_PRESENTER_ID")
        if wanted and wanted != presenter.get("presenter_id"):
            presenter["presenter_id"] = wanted
            changed.append(f"avatar ({wanted})")
        if changed:
            update["presenter"] = {k: presenter[k] for k in PRESENTER_WRITABLE if k in presenter}
        call("PATCH", f"/agents/{agent_id}", api_key, update)
        print(f"Updated the prompt and prompt settings{''.join(', ' + c for c in changed)}"
              f" of agent {agent_id}")
    else:
        agent_id = call("POST", "/agents", api_key, body)["id"]
        print(f"Created agent {agent_id}")

    updates = {"DID_AGENT_ID": agent_id}
    if args.new_client_key or not os.getenv("DID_CLIENT_KEY"):
        domain = os.getenv("DID_ALLOWED_DOMAIN", "https://avatar-2.chateval.org")
        key = call("POST", f"/agents/{agent_id}/client-keys", api_key,
                   {"allowed_domains": [domain], "name": "avatar-2"})["client_key"]
        updates["DID_CLIENT_KEY"] = key
        print(f"Created client key for {domain}")
    save_env(ENV_FILE, updates)
    print(f"Saved {', '.join(updates)} to {ENV_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
