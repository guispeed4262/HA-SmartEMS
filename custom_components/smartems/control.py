"""Explicit, volatile arming. No service call from a simulation."""
import asyncio
from datetime import datetime, UTC
from uuid import uuid4
from .engine import finite


def faults(m, now):
    cfg = m.config
    issues = []
    keys = ["grid_power","battery_power","battery_soc","pv_1"]
    if cfg.get("pv_2"):
        keys.append("pv_2")
    if cfg.get("ev_power"):
        keys += ["ev_power","ev_connected"]
        if cfg["goal_kwh"]:
            keys.append("ev_energy")
    if cfg.get("link_ok"):
        keys.append("link_ok")
    for key in keys:
        state = m.state(key)
        if not state or state.state in ("unknown","unavailable","") or (key=="link_ok" and state.state!="on"):
            issues.append(key+" indisponible")
        elif not 0 <= (now-getattr(state,"last_reported",state.last_updated)).total_seconds() <= cfg["stale_s"]:
            issues.append(key+" périmé")
    if not any((s:=m.state(k)) and finite(s.state) is not None and float(s.state)>=0
               and 0 <= (now-getattr(s,"last_reported",s.last_updated)).total_seconds() <= 43200
               for k in ("forecast_remaining","meteo_remaining")):
        issues.append("Prévision restante absente ou périmée")
    return issues


class Control:
    def __init__(self, m, store):
        self.m = m
        self.store = store
        self.armed = False
        self.dirty = False
        self.message = "Simulation"
        self.last = None
        self.lock = asyncio.Lock()

    def ready(self):
        c = self.m.config
        return (c.get("allow_pilot",False) and all(c.get(k) for k in ("apply_script","native_script","feedback","link_ok"))
                and c["apply_script"] != c["native_script"]
                and c["charge_kw"]<=c["inverter_kw"] and c["max_discharge_kw"]<=c["inverter_kw"])

    async def start(self):
        self.dirty = bool((await self.store.async_load() or {}).get("dirty"))
        if self.dirty:
            self.message = "Incident précédent : retour natif à confirmer avant réarmement"

    async def arm(self):
        async with self.lock:
            if self.dirty or self.armed or not self.ready() or faults(self.m,datetime.now(UTC)) or self.m.latest.get("missing_inputs"):
                raise ValueError("Vérifier mesures, liaison, scripts et acquittement")
            self.armed = True
            self.message = "Armé · attente du prochain relevé"

    async def send(self, key, values):
        script = self.m.config[key]
        token = uuid4().hex
        async with asyncio.timeout(15):
            await self.m.hass.services.async_call("script", script.split(".",1)[1],
                dict(values,request_id=token),blocking=True)
            while True:
                feedback = self.m.state("feedback")
                if feedback and feedback.state == token:
                    return
                await asyncio.sleep(.25)

    async def restore(self, reason):
        self.armed = False
        self.last = None
        self.message = reason
        if not self.dirty:
            return
        try:
            await self.send("native_script",{})
            await self.store.async_save({"dirty":False})
            self.dirty = False
            self.message += " · retour natif confirmé"
        except Exception:
            self.message += " · ÉCHEC retour natif, vérifier les équipements"

    async def stop(self, reason="Arrêt manuel"):
        self.armed = False
        async with self.lock:
            await self.restore(reason)

    async def apply(self, command, issues, tick):
        if not self.armed:
            return "simulated"
        async with self.lock:
            if not self.armed:
                return "simulated"
            if issues or not command or not self.ready():
                await self.restore("Blocage : "+", ".join(issues or ["consigne absente"]))
                return "blocked"
            if not tick:
                if not self.last or not any(command[k] < self.last[k] for k in ("ev_a","discharge_w","grid_w")):
                    return "simulated"
                # Between ticks only decrease limits. Do not start a new load.
                command = dict(command)
                for k in ("ev_a","discharge_w","grid_w"):
                    command[k] = min(command[k],self.last[k])
            try:
                if not self.dirty:
                    await self.store.async_save({"dirty":True})
                    self.dirty = True
                if not self.armed:
                    return "blocked"
                await self.send("apply_script",dict(command,lease_s=90))
                self.last = command
                self.message = "Commande confirmée"
                return "executed"
            except Exception:
                await self.restore("Consigne non confirmée")
                return "blocked"
