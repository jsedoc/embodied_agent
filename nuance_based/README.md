# nuance_based

A standardized-patient agent ("Lisa", 23, severe depression, MADRS total = 54)
that runs on Nuance Labs (platform.nuancelabs.ai) with the `nuance_live`
interface and the `mira` persona. API docs: https://docs.nuancelabs.ai/

## How a Nuance conversation starts

1. **Your server** calls `POST https://api.nuancelabs.ai/session-tokens` with the
   API key (`Authorization: Bearer nk_…`). The body is `agent_config.json`
   (personality, interface, interface_setup, end_user_id). It returns a session
   token `st_…`, and the token fixes the persona, prompt and tools.
2. **Your page or app** calls `POST /conversation` with that `st_` token and joins
   the LiveKit room it creates (see https://docs.nuancelabs.ai/connect and
   https://docs.nuancelabs.ai/js-sdk).

The `nk_` key stays on the server. Only the short-lived `st_` token goes to the browser.

## Files

| File | Purpose |
| --- | --- |
| `agent_config.json` | Session-token request body: persona, system prompt, `show_note` tool delegation |
| `create_session.py` | Mints a session token from `agent_config.json` (step 1) |
| `.env.example` | Template for the local `.env` |
| `requests-page/index.html` | Source of the "Lisa prompt requests" claude.ai artifact (see below) |

## Setup

1. `cp .env.example .env` and fill in:
   - `NUANCELABS_API_KEY`: your `nk_` key from platform.nuancelabs.ai
   - `NUANCE_END_USER_ID`: your own id for the participant, such as a hash or a
     study id. Use only letters, digits and `_ . : -`, never an email or a name.
2. `pip install python-dotenv` (optional; you can export the variables instead)
3. `python create_session.py --dry-run` prints the request body.
4. `python create_session.py` mints the token and prints `token`, `expires_at`
   and `warnings`.

`.env` is covered by the repo's `.gitignore`. Keep keys out of
`agent_config.json` and every other tracked file.

## Prompt change requests

`requests-page/index.html` is the page behind a claude.ai artifact where the team
writes changes they want in Lisa's behaviour and presses **Apply & restart**.
The page only queues requests in the artifact's database: it can't reach the
server. Claude applies them on request: it edits `personality.system_prompt`
with Python's `json` module, restarts the token service, and marks each
request Applied or Declined with a note.

Database layout:

| Path | Fields |
| --- | --- |
| `requests/<id>` | `text`, `by`, `at`, `status` (`pending`, `applied`, `declined`), `note` |
| `restarts/<id>` | `by`, `at`, `status` (`pending`, `done`, `failed`), `requests`, `note` |
| `status/current` | `prompt`, `updatedAt` (only the owner can write it) |

The token service reads `agent_config.json` for every new token, so a new
prompt reaches the next conversation that starts. A conversation already
running keeps its old prompt.
