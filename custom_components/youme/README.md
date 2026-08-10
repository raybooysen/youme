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

Each door discovered by the proxy becomes its own **device** with a single **button**
entity. Press the button to unlock that door. Because each gate is a separate device, you
can assign it to an area (`Outside Parking`, `Patio`, …) from its device page.

A **YouMe** hub device carries two connectivity sensors:

| Entity | Meaning |
|---|---|
| `binary_sensor.youme_proxy` | `on` while the local youme-proxy is answering |
| `binary_sensor.youme_system_status` | `on` while the upstream service reports itself healthy |

Both sensors stay *available* when the proxy is unreachable and report `off` instead — an
unavailable sensor cannot tell you about an outage. The gate buttons do the opposite: they
go unavailable when the proxy cannot be reached, so a press that could not possibly open
the gate is never silently accepted.

Entity IDs are derived once, when the entity is first registered. Renaming a device or
entity later in the UI does not change an existing `entity_id`, so automations keep working.

## Reconfiguring

If the proxy moves or the API key is rotated, use **Reconfigure** on the integration rather
than removing and re-adding it. Removing the integration deletes its entities, and any
automation referencing them breaks. A rejected API key triggers a re-authentication prompt
automatically.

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
| Integration shows "Retrying setup" | The proxy is not answering yet. HA retries automatically with backoff — no reload needed once the proxy is up. |
| Buttons show as unavailable | The proxy is unreachable; check `binary_sensor.youme_proxy`. |
| Button press reports an error | The unlock reached the proxy but failed. Check proxy logs: `docker compose logs -f` |

## Development

```bash
uv venv --python 3.14 .venv
uv pip install -r requirements_test.txt
.venv/bin/python -m pytest
```

`requirements_test.txt` pins the `homeassistant` version to match the deployed container.
Bump it in lockstep with that image, not ahead of it.
