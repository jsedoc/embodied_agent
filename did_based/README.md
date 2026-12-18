# did_based

A D-ID version of the standardized-patient avatar ("Michael", 23, severe
depression, MADRS = 54), served at **avatar-2.chateval.org**. It's the
fallback while the Nuance platform is down. The Nuance site on
avatar-1.chateval.org keeps running unchanged.

The persona prompt is not copied here. `setup_agent.py` reads it from
`../nuance_based/agent_config.json`, so both avatars always play the same patient.

## How it fits on the host

avatar-1 and avatar-2 resolve to the same machine. nginx tells them apart by
hostname:

```
avatar-1.chateval.org --nginx--> existing Nuance site (unchanged)
avatar-2.chateval.org --nginx--> 127.0.0.1:8003  (server.py, this folder)
```

## Files

| File | Purpose |
| --- | --- |
| `setup_agent.py` | Creates or updates the D-ID agent with the shared prompt, and mints a browser client key locked to avatar-2 |
| `server.py` | Serves the avatar page on port 8003 (standard library only) |
| `index.html` | Page with D-ID's embed script |
| `deploy/avatar-2.nginx.conf` | nginx server block for avatar-2 → 8003 |
| `deploy/did-avatar.service` | systemd unit that keeps `server.py` running |

## Deploy on the host (ssh joao_sedoc@avatar-1.chateval.org)

```bash
# Separate checkout: don't switch branches in the folder the Nuance site runs from.
git clone -b claude/remove-api-keys-65hJo https://github.com/jsedoc/embodied_agent ~/did-avatar
cd ~/did-avatar/did_based
ss -ltn | grep -q ':8003 ' && echo "8003 is taken: pick another PORT"
cp .env.example .env && chmod 600 .env && nano .env      # paste DID_API_KEY
python3 setup_agent.py                                    # creates the agent + client key
PORT=8003 python3 server.py &  curl -s localhost:8003/healthz; kill %1   # quick check

sudo cp deploy/did-avatar.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now did-avatar
sudo cp deploy/avatar-2.nginx.conf /etc/nginx/sites-available/avatar-2
sudo ln -sf /etc/nginx/sites-available/avatar-2 /etc/nginx/sites-enabled/avatar-2
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d avatar-2.chateval.org
```

The service file expects the checkout at `~/did-avatar`; adjust
`WorkingDirectory` if you put it elsewhere. If you choose another port, change it in both the service
file and the nginx block.

## Changing the prompt

Edit `nuance_based/agent_config.json`, then run `python3 setup_agent.py` again.
It updates the existing agent (`DID_AGENT_ID` in `.env`) and leaves the client
key as is. No restart is needed: the page loads the agent by id.
