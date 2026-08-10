# Modernize the YouMe entity model

## Goal

The six entities this integration creates are functional but sit in Home Assistant's
pre-2022 entity shape: no device, legacy naming, no availability. Bring them up to the
modern shape **without changing any `unique_id` or `entity_id`**, because live automations
depend on them.

Three concrete outcomes:

1. Each gate becomes a **device**, so it has a device page and can be assigned to an area.
2. Entities opt into **`has_entity_name`**, so naming is device-scoped.
3. Buttons report **availability**, so a press against a dead proxy is not silently accepted.

A fourth change falls out of the above and is the real robustness win: the button platform
stops doing a bare, unguarded HTTP fetch during setup.

## Read this before you touch anything

**Production is running uncommitted code.** As of 2026-08-09 the files deployed at
`/config/custom_components/youme/` on `stack-zero` are byte-identical to the working tree
at `~/source/youme`, which is on branch `add-door-logging` with:

- uncommitted modifications to `custom_components/youme/binary_sensor.py` and
  `manifest.json` (version bumped `1.0.0` → `1.1.0`)
- an untracked `youme-proxy/internal/handler/status_test.go`

Last commit is `3a141eb Add door query at startup and door-name unlock logging`.
**Commit or otherwise capture that state before layering this work on top**, or the
diff will be impossible to reason about and a rollback will have nothing to roll back to.

### Deployment environment

| Thing | Value |
|---|---|
| Host | `ray@stack-zero` (SSH, key auth, no password) |
| HA | Docker container `homeassistant`, `ghcr.io/home-assistant/home-assistant:stable`, **2026.8.1** |
| Network mode | `host` — this is why `proxy_url` is `http://localhost:7777` and works |
| HA config | `/home/ray/apps/homeassistant/config` on the host → `/config` in the container |
| Component | `/config/custom_components/youme/` |
| Proxy | container `youmeproxy`, image `stack-two:5000/youme-proxy:latest`, port 7777, restart `unless-stopped` |
| Deploy method | manual copy per the README. No script, no CI, no `depends_on` between the two containers |

## Current state, verified

All six entities are registered (`core.entity_registry`) with a `unique_id` and a
`config_entry_id` of `01KH6F61E40V5MD54C4E4AFECM`. Every one of them has
`device_id: null`, `area_id: null`, `has_entity_name: false`.

| entity_id | unique_id | doorId | doorType |
|---|---|---|---|
| `button.youme_side_gate` | `youme_30052` | 30052 | 2 |
| `button.youme_auto_swing_gate` | `youme_30053` | 30053 | 2 |
| `button.youme_left_side_gate` | `youme_30287` | 30287 | 3 |
| `button.youme_right_side_gate` | `youme_30288` | 30288 | 3 |
| `binary_sensor.youme_proxy` | `youme_proxy_health` | — | — |
| `binary_sensor.youme_system_status` | `youme_system_status` | — | — |

`doorType` 2 and 3 correlate with different `sipAccount` formats (serial-style
`dpower10d83add82f931` vs MAC-style `dpower1096-1C-24-72-33-36`), which suggests two
hardware generations. **We do not know what the field actually means** — do not encode a
guess about it into `model` strings.

### What depends on these entity_ids

`/config/automations.yaml` on stack-zero, two automations, both pressing
`button.youme_auto_swing_gate` on a zone-enter trigger:

- id `1770818379909` — "Open Gate on Ray arriving home" (`person.ray_booysen`)
- id `1770981014103` — "Sarah Arrives at home, open gate" (`person.sarah_booysen`)

These open a real gate at a real home. Treat them as production.

## Constraints

1. **`unique_id` values are frozen.** Changing one orphans the existing registry entry and
   creates a fresh entity with a `_2` suffix, silently breaking both automations. The
   current values are listed above; keep them exactly.
2. **`entity_id` values must survive.** They will, as long as `unique_id` is unchanged —
   the registry entry wins over anything the integration suggests. See the note on
   `self.entity_id` below.
3. **Do not press a button to test.** Every press unlocks a physical gate. Test the
   failure paths (proxy down, auth wrong) freely; get explicit sign-off from Ray before
   exercising an actual unlock.
4. Proxy API is unchanged by this work. Available routes are exactly:
   `GET /healthz`, `GET /api/v1/doors`, `GET /api/v1/status`,
   `POST /api/v1/doors/{id}/unlock` (`youme-proxy/cmd/proxy/main.go:71-77`).

## Design

### 1. Introduce a `DataUpdateCoordinator`

Today `binary_sensor.py` opens a brand-new `aiohttp.ClientSession()` on every poll, for
each of two sensors, every 60 seconds — roughly 2,900 throwaway sessions a day. Separately,
`button.py:async_setup_entry` does its own blocking `GET /api/v1/doors` at setup.

Replace both with one coordinator created in `__init__.py`:

- Use `homeassistant.helpers.aiohttp_client.async_get_clientsession(hass)`. Never construct
  a `ClientSession` inside an entity.
- Poll every 60s (matches today's `SCAN_INTERVAL`), fetching `/api/v1/doors` and
  `/api/v1/status`, and expose something like
  `{"doors": [...], "status_flag": bool, "reachable": bool}`.
- Store it in `hass.data[DOMAIN][entry.entry_id]` in place of the raw `entry.data` dict.
- Call `await coordinator.async_config_entry_first_refresh()` in `async_setup_entry`.

That last line is the important one. It raises `ConfigEntryNotReady` on failure, so HA
retries with backoff instead of giving up.

**The bug this fixes:** `button.py`'s current `async_setup_entry` calls the proxy with no
`try`/`except`. If the proxy isn't answering when HA starts, the exception propagates, the
button platform fails, HA does *not* retry, and all four buttons disappear until someone
reloads the integration — taking both arrival automations with them. Nothing enforces
start order: there is no compose `depends_on`, and on the current boot the proxy started
at 05:00:44 while HA started at 05:23:28. Today's ordering is luck.

### 2. Add devices

Recommended shape — a hub plus one device per gate:

- **Hub / service device**: `identifiers={(DOMAIN, entry.entry_id)}`, name `"YouMe"`,
  manufacturer `"Eazable"`. Both binary sensors attach here; they describe the
  proxy and the upstream service, not any one gate.
- **Per-gate device**: `identifiers={(DOMAIN, f"door_{door_id}")}`, name = the door's
  `displayName`, `via_device` = the hub. One button each.

Per-gate devices are worth the extra code because the gates are physically in different
places, and a device is what lets Ray drop each one into the right area (`Outside Parking`,
`Patio`, …). A single lumped device would make that impossible.

Leave `model` alone unless you learn what `doorType` means. `sw_version` is not available
from the API.

### 3. `has_entity_name`, carefully

Set `_attr_has_entity_name = True` on all entity classes.

For the buttons, also set **`_attr_name = None`**, making them device-name-only entities.
With a per-gate device named "Side Gate", the friendly name resolves to `Side Gate` —
byte-identical to today. If you instead set `_attr_name = "Unlock"`, the friendly name
becomes `Side Gate Unlock`; entity_ids are unaffected, but every dashboard card and voice
phrase changes. Don't do that as a side effect of this refactor.

For the binary sensors under the "YouMe" hub, `_attr_name = "Proxy"` and
`_attr_name = "System status"` give `YouMe Proxy` / `YouMe System status` — near-identical
to the current `YouMe Proxy` / `YouMe System Status`. The lowercase `s` is the correct
modern style (sentence case); accept the cosmetic change or set `"System Status"` if Ray
prefers exact parity.

### 4. Availability — and the trap in it

Make the buttons `CoordinatorEntity` subclasses. That gives `available` from
`coordinator.last_update_success` for free, so a button goes unavailable when the proxy is
unreachable instead of accepting a press that goes nowhere.

**Do not do the same to `binary_sensor.youme_proxy`.** Its entire job is to report `off`
when the proxy is down. If it inherits coordinator availability it will go *unavailable* at
exactly the moment it is supposed to be reporting *false*, and the signal is lost. Override
`available` to return `True` unconditionally on that entity, and derive `is_on` from
`coordinator.last_update_success`. The same reasoning applies to
`binary_sensor.youme_system_status`, which must stay available in order to report a `false`
`flag` from the upstream service.

Write a comment there. It looks like an inconsistency and someone will "fix" it later.

### 5. Leave `self.entity_id` alone

`button.py:57` sets `self.entity_id` by hand. This is non-idiomatic but currently harmless:
HA takes it as `internal_integration_suggested_object_id` and passes it as
`suggested_object_id`, which only applies when the registry entry is first created
(`homeassistant/helpers/entity_platform.py:884-906` and `:1031`). Existing entries keep
their `entity_id`, and UI renames still win.

It is tempting to delete it as cleanup. **Don't, unless you check what replaces it.** With
`has_entity_name = True` and device-name-only entities, a *fresh* install would derive
object ids from the device name — yielding `button.side_gate`, not `button.youme_side_gate`.
Existing installs are unaffected either way, but new users of the repo would get different
ids than the README documents. Keeping the explicit assignment preserves the `youme_`
prefix for everyone. If you do remove it, update `custom_components/youme/README.md`, which
shows `button.youme_side_gate` in its dashboard example.

## Out of scope

- **`lock` instead of `button`.** Semantically a gate you unlock is a lock, and a `lock`
  entity would get proper HomeKit/Google/Alexa treatment plus `lock.open`. It needs door
  *state*, which neither the proxy nor the Eazable API exposes today — `/api/v1/status`
  returns a single global `{"code":0,"flag":true,"msg":"Success"}`, not per-door state.
  A stateless `lock` is worse than a `button`. Revisit only if the upstream API gains state.
- Any change to the proxy's HTTP API.
- `entity_category` — these are primary controls, not config/diagnostic. Leave unset.

## Verification

Deploy: copy `custom_components/youme/` to `/config/custom_components/youme/` on
stack-zero and restart the `homeassistant` container. Bump `manifest.json` to `1.2.0`.

1. **Registry preserved.** All six `entity_id`s unchanged, all six `unique_id`s unchanged,
   and `device_id` now non-null on all six:

   ```bash
   ssh ray@stack-zero 'docker exec homeassistant python3 -c "
   import json
   E=json.load(open(\"/config/.storage/core.entity_registry\"))[\"data\"][\"entities\"]
   for e in E:
     if e[\"platform\"]==\"youme\":
       print(e[\"entity_id\"], e[\"unique_id\"], e[\"device_id\"], e[\"has_entity_name\"])
   "'
   ```

   Six rows. Any `_2` suffix means a `unique_id` changed — stop and fix it.

2. **Devices created.** Same check against `core.device_registry`: one hub plus four gates,
   gates carrying `via_device_id` pointing at the hub.

3. **Automations still resolve.** `button.youme_auto_swing_gate` must still exist and be
   referenced by automations `1770818379909` and `1770981014103`. Check the HA log for
   "Unable to find referenced entities" after restart.

4. **The startup race is actually fixed.** `docker stop youmeproxy`, restart the HA
   container, and confirm: the config entry goes to "Retrying setup" rather than "Failed to
   set up", buttons exist but report unavailable, `binary_sensor.youme_proxy` reports `off`
   (not unavailable). Then `docker start youmeproxy` and confirm everything recovers
   without a manual reload. **This is the acceptance test for the whole change.**

5. Confirm no unlock was triggered: `docker logs youmeproxy | grep "unlocking door"` should
   show nothing new.

Rollback is a copy of the previous files back into `/config/custom_components/youme/` plus
a container restart. Take a copy before you deploy.

## Appendix: files in play

- `custom_components/youme/__init__.py` — coordinator lives here; currently just stashes `entry.data`
- `custom_components/youme/button.py` — 4 buttons, unguarded setup fetch at `:29-36`, manual `entity_id` at `:57`
- `custom_components/youme/binary_sensor.py` — 2 sensors, per-poll `ClientSession`, `SCAN_INTERVAL = 60s`
- `custom_components/youme/config_flow.py` — no change needed; already validates `/healthz` then auth
- `custom_components/youme/const.py` — `DOMAIN`, `CONF_PROXY_URL`, `CONF_API_KEY`
- `custom_components/youme/manifest.json` — bump to `1.2.0`; note `documentation` points at
  `github.com/raymonddeng/youme` while the git remote is `github.com/raybooysen/youme`
- `custom_components/youme/README.md` — update if entity_id derivation changes
