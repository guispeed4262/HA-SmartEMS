# HA-SmartEMS

Smart Energy Management System for Home Assistant.

> **Development status:** initial project scaffold. Not yet ready for production use.

## Goal

Integrate Huawei Solar, solar production forecasts (Solcast and Open-Meteo), time-of-use tariffs and home battery monitoring into a modular Home Assistant custom integration.

- No direct Huawei Modbus connections: use the existing Huawei Solar integration entities.
- Automatic battery charging from the grid is disabled by design.
- Battery control remains in simulation-only mode until validated safeguards are implemented.
- Preserve the existing V6.1 dashboard until a tested migration is available.
- Future EV charger integration is out of scope for V7.

## Planned installation (development preview)

HACS > Custom repositories > `https://github.com/guispeed4262/HA-SmartEMS` > Integration.

A HACS-downloadable integration is not necessarily ready to operate. Do not install on production until an announced, tested release.

## License

MIT (see `LICENSE`).
