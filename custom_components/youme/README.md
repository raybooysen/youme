# YouMe Home Assistant Integration

Custom Home Assistant integration for unlocking condo doors via the [youme-proxy](../../youme-proxy/).

## Prerequisites

- A running instance of [youme-proxy](../../youme-proxy/)
- The API key configured in the proxy's `.env`

## Installation

Copy this folder into your Home Assistant config directory:

```bash
# HA OS / Container (via Samba or SSH add-on):
cp -r custom_components/youme/ /config/custom_components/youme/

# HA Core:
cp -r custom_components/youme/ ~/.homeassistant/custom_components/youme/
```

Restart Home Assistant.

## Setup

1. Go to **Settings** > **Devices & Services** > **Add Integration**
2. Search for **YouMe**
3. Enter your proxy URL (e.g., `http://your-proxy-host:7777`) and API key
4. Click **Submit**

The integration validates connectivity before completing setup.

## Entities

A **button** entity is created for each door discovered by the proxy. Press the button to unlock the corresponding door.

## Dashboard Example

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

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Integration not in list | Verify `custom_components/youme/` path and restart HA |
| "Cannot connect to proxy" | Check proxy URL is reachable: `curl http://<proxy>:7777/healthz` |
| "Invalid API key" | Ensure API key matches the proxy's `API_KEY` env var |
| Button press does nothing | Check proxy logs: `docker compose logs -f` |
