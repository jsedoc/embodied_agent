"""Mint a Nuance Labs session token (st_...) from agent_config.json.

Calls POST https://api.nuancelabs.ai/session-tokens with the nk_ API key
(docs: https://docs.nuancelabs.ai/reference/api). The returned st_ token is
what a page or app uses to POST /conversation and join the LiveKit room.

Secrets are read from the environment (or a local, gitignored .env file):
    NUANCELABS_API_KEY   - API key from platform.nuancelabs.ai (never commit it)
    NUANCE_API_URL       - optional; defaults to the session-tokens endpoint
    NUANCE_END_USER_ID   - optional; overrides "end_user_id" in the config

Usage:
    python create_session.py [--config agent_config.json] [--dry-run]
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv is optional
    load_dotenv = None

HERE = Path(__file__).resolve().parent
DEFAULT_API_URL = "https://api.nuancelabs.ai/session-tokens"
END_USER_ID_RE = re.compile(r"^[A-Za-z0-9_.:\-]{1,128}$")


def load_config(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        config = json.load(f)
    end_user_id = os.getenv("NUANCE_END_USER_ID")
    if end_user_id:
        config["end_user_id"] = end_user_id
    return config


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=str(HERE / "agent_config.json"))
    parser.add_argument("--dry-run", action="store_true",
                        help="print the request body without sending it")
    args = parser.parse_args()

    if load_dotenv:
        load_dotenv(HERE / ".env")

    config = load_config(Path(args.config))

    if args.dry_run:
        print(json.dumps(config, indent=2, ensure_ascii=False))
        return 0

    api_key = os.getenv("NUANCELABS_API_KEY")
    api_url = os.getenv("NUANCE_API_URL") or DEFAULT_API_URL
    if not api_key:
        sys.exit("NUANCELABS_API_KEY is not set (put it in nuance_based/.env).")
    end_user_id = config.get("end_user_id")
    if end_user_id in (None, "", "YOUR_USER_ID"):
        sys.exit("Set NUANCE_END_USER_ID or edit end_user_id in the config.")
    if not END_USER_ID_RE.match(end_user_id):
        sys.exit("end_user_id may only use letters, digits and _ . : - "
                 "(max 128); never an email address or a name.")

    request = urllib.request.Request(
        api_url,
        data=json.dumps(config).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')}")

    try:
        print(json.dumps(json.loads(body), indent=2))
    except json.JSONDecodeError:
        print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
