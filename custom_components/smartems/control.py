"""Explicit, volatile arming. No service call from a simulation."""
import asyncio
from datetime import datetime, UTC
from uuid import uuid4
from .engine import finite
from .ev_driver import EVDriver
from .modes import selected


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
        self.armed = self.dirty = False
        self.message = "Simulation"
        self.last = None
        self.lock = asyncio.Lock()
        self.ev = EVDriver(m)
        self.scope = ()
        self.pending = {}
        self.watchdog = None

    def ready(self):
        c = self.m.config
        scope = selected(c)
        if not c.get("allow_pilot") or not scope:
            return False
        if "ev" in scope and not self.ev.ready():
            return False
        if "battery" in scope and (not c.get("link_ok") or max(c["charge_kw"],c["max_discharge_kw"])>c["inverter_kw"]):
            return False
        for module in scope:
            if module=="ev":
                continue
            if not c.get("feedback") or not all(self.m.hass.services.has_service("script",f"smartems_{module}_{action}") for action in ("apply","native")):
                return False
        return True

    async def start(self):
        saved = await self.store.async_load() or {}
        self.dirty = bool(saved.get("dirty"))
        if self.dirty:
            self.pending = saved.get("pending") or {"legacy":None}
            self.ev.original = saved.get("original")
            self.message = "Retour à vérifier avant réarmement"

    async def save(self):
        self.dirty = bool(self.pending)
        await self.store.async_save(dict(dirty=self.dirty,pending=dict(self.pending),original=self.ev.original))

    async def arm(self):
        async with self.lock:
            if self.dirty or self.armed or not self.ready() or faults(self.m,datetime.now(UTC)) or self.m.latest.get("missing_inputs"):
                raise ValueError("Vérifier les modes, les mesures et les actionneurs")
            self.scope = selected(self.m.config)
            self.ev.original = self.ev.current() if "ev" in self.scope else None
            self.armed = True
            self.message = "Armé · "+", ".join(self.scope)

    async def send(self, module, action, values):
        token = uuid4().hex
        async with asyncio.timeout(15):
            await self.m.hass.services.async_call("script",f"smartems_{module}_{action}",
                dict(values,request_id=token),blocking=True)
            while True:
                feedback = self.m.state("feedback")
                if feedback and feedback.state == token:
                    return
                await asyncio.sleep(.25)

    def expire(self):
        if self.armed:
            self.m.hass.async_create_task(self.stop("Expiration des consignes"))

    async def restore(self, reason):
        self.armed = False
        if self.watchdog:
            self.watchdog.cancel()
            self.watchdog = None
        self.last = None
        self.message = reason
        if not self.pending:
            return
        for module, identity in list(self.pending.items()):
            # Never reroute a prior incident through the current selection.
            if module not in selected(self.m.config):
                continue
            try:
                if module=="ev":
                    if identity != self.ev.identity():
                        continue
                    await self.ev.restore()
                else:
                    await self.send(module,"native",{})
                del self.pending[module]
            except Exception:
                continue
        await self.save()
        self.message += (" · ÉCHEC retour : "+", ".join(self.pending)) if self.dirty else " · arrêt confirmé"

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
            if issues or not command or not self.ready() or self.scope!=selected(self.m.config):
                await self.restore("Blocage : "+", ".join(issues or ["consigne ou source invalide"]))
                return "blocked"
            if not tick:
                keys = [k for k,module in (("ev_a","ev"),("grid_w","battery"),("discharge_w","battery"),("surplus_w","solar")) if module in self.scope]
                if not self.last or not any(command[k]<self.last[k] for k in keys):
                    return "simulated"
                command = dict(command)
                for k in keys:
                    command[k] = min(command[k],self.last[k])
            try:
                if not self.watchdog:
                    self.watchdog = asyncio.get_running_loop().call_later(90,self.expire)
                for module in self.scope:
                    if not self.armed:
                        return "blocked"
                    if module not in self.pending:
                        self.pending[module] = self.ev.identity() if module=="ev" else True
                        await self.save()
                    if not self.armed:
                        return "blocked"
                    if module=="ev":
                        await self.ev.charge(command["ev_a"],lambda:self.armed)
                    elif module=="battery":
                        await self.send(module,"apply",dict(lease_s=90,grid_w=command["grid_w"],
                            discharge_w=command["discharge_w"],target_soc=command["target_soc"]))
                    else:
                        await self.send(module,"apply",dict(lease_s=90,surplus_w=command["surplus_w"]))
                if not self.armed:
                    return "blocked"
                self.last = command
                self.message = "Confirmé · "+", ".join(self.scope)
                if tick:
                    if self.watchdog:
                        self.watchdog.cancel()
                    self.watchdog = asyncio.get_running_loop().call_later(90,self.expire)
                return "executed"
            except Exception:
                await self.restore("Consigne non confirmée")
                return "blocked"
