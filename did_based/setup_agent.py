"""Create (or update) the D-ID agent for the standardized-patient study.

The persona prompt is read from ../nuance_based/agent_config.json, so the
Nuance and D-ID avatars always run the same patient ("Lisa").

Reads from the environment or did_based/.env (gitignored):
    DID_API_KEY        - D-ID API key (Studio -> API key), sent as "Basic <key>"
    DID_AGENT_ID       - optional; if set, that agent is updated instead of a new one
    DID_PRESENTER_ID   - optional; default v2_public_Amber@0zSz8kflCN
    DID_VOICE_ID       - optional; default en-US-JennyMultilingualV2Neural
    DID_LLM_MODEL      - optional; default gpt-4.1-mini
    DID_ALLOWED_DOMAIN - optional; default https://avatar-2.chateval.org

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
PROMPT_SOURCE = HERE.parent / "nuance_based" / "agent_config.json"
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


# Overrides for D-ID Studio's prompt defaults, which otherwise fight the patient
# prompt: a "Direct and Concise" personality makes her withhold, and the
# customer-service "topics to avoid" (Legal, Pricing, ...) can block a
# clinician's questions. Response length stays governed by the patient prompt
# itself (max_response_length is in words and sits well above it).
PROMPT_CUSTOMIZATION = {
    "personality": "Subdued, flat and hesitant, but cooperative: answers what the "
                   "clinician asks and gives concrete details when asked for specifics.",
    "topics_to_avoid": [],
}


def agent_body() -> dict:
    prompt = json.loads(PROMPT_SOURCE.read_text(encoding="utf-8"))["personality"]["system_prompt"]
    return {
        "preview_name": "Lisa (standardized patient)",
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
        # Existing agent (e.g. made in D-ID Studio): replace only the prompt text,
        # keeping its avatar, voice and the rest of its LLM settings.
        llm = call("GET", f"/agents/{agent_id}", api_key)["llm"]
        llm["instructions"] = body["llm"]["instructions"]
        llm.setdefault("prompt_customization", {}).update(PROMPT_CUSTOMIZATION)
        call("PATCH", f"/agents/{agent_id}", api_key, {"llm": llm})
        print(f"Updated the prompt and prompt settings of agent {agent_id}")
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
