"""Bounded local snapshots, using HA's atomic storage helper."""
from datetime import timedelta
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

class Archive:
    def __init__(self, hass, entry_id):
        self.store = Store(hass, 1, "smartems_" + entry_id)
        self.rows = []
    async def load(self):
        data = await self.store.async_load()
        self.rows = (data or {}).get("rows", [])
    async def append(self, row):
        cutoff = (dt_util.utcnow() - timedelta(days=365)).isoformat()
        self.rows = [r for r in self.rows if r["time"] >= cutoff]
        self.rows.append(row)
        await self.store.async_save({"rows": self.rows})
