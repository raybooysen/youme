# Enhanced door logging for youme-proxy

## Goal

Add operational visibility to the Go proxy:

1. Query the doors once at startup and log them.
2. Log when a door unlock *starts* and when it *completes*.
3. Include the door's display name in unlock logs where known.

No changes to the proxy's HTTP API or the Home Assistant integration.

## Design

### 1. Door-name cache (`internal/eazable/client.go`)

- Add a `doors map[int]string` field to `Client` (door ID → `DisplayName`), guarded
  by the existing `mu` mutex.
- On every successful `GetDoors()`, rebuild the cache as a side effect so it stays
  fresh on each `/doors` call.
- Add `DoorName(doorID int) string` — returns the cached name, or `""` on a miss.
  No live fetch on miss, to keep unlock latency low. A populated cache is the normal
  case because of the startup query.

### 2. Query doors at startup (`cmd/proxy/main.go`)

- After constructing the client, call `client.GetDoors()` once.
- Log `"querying doors"` before, and `"doors retrieved"` with `count` plus a per-door
  entry (`door_id`, `door_name`) after.
- **Non-fatal**: on error, log a `Warn` and continue starting the server. The proxy
  authenticates lazily today; a transient API hiccup must not block startup.

### 3. Unlock start/finish logging (`internal/handler/doors.go`)

- In `UnlockHandler`, resolve the name via `client.DoorName(doorID)`.
- Log `"unlocking door"` with `door_id` and `door_name` *before* calling `UnlockDoor`.
- Keep the existing `"door unlocked"` success log, adding `door_name`.
- `door_name` is the empty string when unknown.

## Resulting logs

- Startup: `"querying doors"` → `"doors retrieved" count=N` + per-door entries.
- Unlock: `"unlocking door" door_id=123 door_name="Front Gate"`
  → `"door unlocked" door_id=123 door_name="Front Gate"`.

## Testing

- `DoorName` returns `""` before any fetch, and the correct name after `GetDoors()`
  populates the cache (extend the existing `httptest`-based client tests).
- Existing unlock/handler tests continue to pass unchanged.
