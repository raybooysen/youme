# YouMe

Open-source proxy and Home Assistant integration for the YouMe/Eazable condo access control system. Unlock your condo doors from Home Assistant.

## Architecture

```
┌──────────────────┐     HTTP/API Key     ┌──────────────────┐      HTTPS       ┌──────────────────┐
│  Home Assistant   │ ──────────────────▶  │   youme-proxy    │ ──────────────▶  │   Eazable API    │
│  (Button Entity)  │                      │   (Go/Docker)    │                  │ (gw.eazable.asia)│
└──────────────────┘                      └──────────────────┘                  └──────────────────┘
```

Two components:

1. **[youme-proxy](youme-proxy/)** — Go REST proxy that handles Eazable API authentication, token management, and exposes a clean API for door control. Runs as a Docker container.

2. **[custom_components/youme](custom_components/youme/)** — Home Assistant custom integration that creates button entities for each door, backed by the proxy.

## Quick Start

### 1. Run the proxy

```bash
cd youme-proxy
cp .env.example .env
# Edit .env with your Eazable account credentials and a random API key
docker compose up -d
```

### 2. Install the HA integration

Copy `custom_components/youme/` into your Home Assistant `config/custom_components/` directory, restart HA, then add the integration via Settings > Integrations > Add Integration > YouMe.

See each component's README for detailed setup instructions.

## Requirements

- An active YouMe/Eazable account (Singapore condo access control)
- Docker (for the proxy)
- Home Assistant (for the integration)

## License

MIT
