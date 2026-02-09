# youme-proxy

REST proxy for the YouMe/Eazable condo access control API. Handles authentication, token management, and exposes a clean API for unlocking doors.

## Quick Start

```bash
cp .env.example .env
# Edit .env with your credentials
docker compose up -d
```

## Building from Source

```bash
# With Docker
docker compose build

# Without Docker
go build -o youme-proxy ./cmd/proxy
./youme-proxy
```

## Configuration

| Variable           | Required | Description                    | Example              |
|--------------------|----------|--------------------------------|----------------------|
| `EAZABLE_PHONE`    | Yes      | Phone number (no country prefix) | `91234567`         |
| `EAZABLE_PASSWORD` | Yes      | Plaintext password (MD5-hashed internally) | `MyPassword` |
| `EAZABLE_COUNTRY`  | No       | Country code (default: `65`)   | `65`                 |
| `API_KEY`          | Yes      | API key for proxy auth         | `my-secret-key`      |
| `PORT`             | No       | Listen port (default: `7777`)  | `8080`               |
| `LOG_LEVEL`        | No       | Log level (default: `info`)    | `debug`              |

## API Endpoints

| Method | Path                              | Auth     | Description        |
|--------|-----------------------------------|----------|--------------------|
| GET    | `/healthz`                        | No       | Health check       |
| GET    | `/api/v1/doors`                   | API Key  | List doors         |
| GET    | `/api/v1/status`                  | API Key  | Upstream maintenance check |
| POST   | `/api/v1/doors/{doorId}/unlock`   | API Key  | Unlock a door      |

All protected endpoints require `Authorization: Bearer <API_KEY>` header.

## Testing with curl

Replace `API_KEY` with the value from your `.env` file. If running locally, the default URL is `http://localhost:7777`.

### Health check (no auth required)

```bash
curl -s http://localhost:7777/healthz | jq
```

Expected response:
```json
{"status": "ok"}
```

### List doors

```bash
curl -s \
  -H "Authorization: Bearer ${API_KEY}" \
  http://localhost:7777/api/v1/doors | jq
```

Expected response:
```json
[
  {
    "doorId": 10001,
    "id": 10001,
    "displayName": "Main Gate",
    "doorType": 2,
    "showLock": true,
    "showQr": true,
    "sipAccount": "sip-account-1"
  },
  {
    "doorId": 10002,
    "id": 10002,
    "displayName": "Side Gate",
    "doorType": 2,
    "showLock": true,
    "showQr": true,
    "sipAccount": "sip-account-2"
  }
]
```

### Unlock a door

```bash
curl -s -X POST \
  -H "Authorization: Bearer ${API_KEY}" \
  http://localhost:7777/api/v1/doors/10001/unlock | jq
```

Expected response (success):
```json
{"success": true}
```

### Verify auth is enforced

```bash
# No header — should return 401
curl -s http://localhost:7777/api/v1/doors
# {"error":"missing Authorization header"}

# Wrong key — should return 403
curl -s -H "Authorization: Bearer wrong-key" http://localhost:7777/api/v1/doors
# {"error":"invalid API key"}
```

## Home Assistant Integration Setup

### Prerequisites

- youme-proxy running and accessible from your HA instance (e.g. `http://your-proxy-host:7777`)
- The API key you configured in the proxy's `.env`

### Step 1: Install the custom component

Copy the `custom_components/youme/` folder from this repo into your Home Assistant config directory:

```bash
# If using HA OS / Container — via the Samba or SSH add-on:
cp -r custom_components/youme/ /config/custom_components/youme/

# If using HA Core:
cp -r custom_components/youme/ ~/.homeassistant/custom_components/youme/
```

Your HA config directory should look like:
```
config/
├── configuration.yaml
├── custom_components/
│   └── youme/
│       ├── __init__.py
│       ├── button.py
│       ├── config_flow.py
│       ├── const.py
│       ├── manifest.json
│       ├── strings.json
│       └── translations/
│           └── en.json
```

### Step 2: Restart Home Assistant

Restart HA so it picks up the new integration.

### Step 3: Add the integration

1. Go to **Settings** > **Devices & Services** > **Add Integration**
2. Search for **YouMe**
3. Enter:
   - **Proxy URL**: the address of your youme-proxy (e.g. `http://your-proxy-host:7777`)
   - **API Key**: the `API_KEY` from your proxy's `.env`
4. Click **Submit**

The integration validates connectivity and auth before completing setup.

### Step 4: Use the buttons

Button entities are created automatically for each door discovered by the proxy. Press a button to unlock the corresponding door. Add them to your dashboard, use them in automations, or trigger via the service call `button.press`.

### Dashboard card example

```yaml
type: horizontal-stack
cards:
  - type: button
    entity: button.youme_main_gate
    name: Main Gate
    icon: mdi:gate
    tap_action:
      action: toggle
  - type: button
    entity: button.youme_side_gate
    name: Side Gate
    icon: mdi:gate
    tap_action:
      action: toggle
```

### Troubleshooting

| Problem | Fix |
|---------|-----|
| Integration not showing in list | Check `custom_components/youme/` is in the right path and restart HA |
| "Cannot connect to proxy" during setup | Verify the proxy URL is reachable from HA (`curl http://<proxy>:7777/healthz`) |
| "Invalid API key" during setup | Check the API key matches the `API_KEY` in the proxy's `.env` |
| Button press does nothing | Check youme-proxy logs (`docker compose logs -f`) for errors |
