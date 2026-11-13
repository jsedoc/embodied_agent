# nuance_based

A standardized-patient agent ("Lisa", 23, severe depression, MADRS total = 54)
that runs on the Nuance Labs platform (platform.nuancelabs.ai) with the
`nuance_live` interface and the `mira` persona.

## Files

| File | Purpose |
| --- | --- |
| `agent_config.json` | Request body: interface, persona, system prompt, `show_note` tool delegation |
| `create_session.py` | Sends `agent_config.json` to the Nuance API |
| `.env.example` | Template for the local `.env` |

## Setup

1. `cp .env.example .env` and fill in:
   - `NUANCELABS_API_KEY`: your key from platform.nuancelabs.ai
   - `NUANCE_API_URL`: the session-creation endpoint from the Nuance Live API docs
   - `NUANCE_END_USER_ID`: the end-user id for the session
2. `pip install python-dotenv` (optional; you can export the variables instead)
3. `python create_session.py --dry-run` prints the request body.
4. `python create_session.py` sends it.

`.env` is covered by the repo's `.gitignore`. Keep keys out of
`agent_config.json` and every other tracked file.

The script sends the key as `Authorization: Bearer <key>`. If the Nuance docs
specify a different header, change it in `create_session.py`.
