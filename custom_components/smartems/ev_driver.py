"""Connector-scoped Smappee actuator. No script or inverter service calls."""
import asyncio
from datetime import datetime, UTC
from .engine import finite, POWER

KEYS = ("ev_switch", "ev_current_limit", "ev_power", "ev_connected")


def validate_connector(m):
    from homeassistant.helpers import entity_registry as er
    registry = er.async_get(m.hass)
    device = None
    for key, domain, translation in (
        ("ev_switch", "switch", "evcc_charging"),
        ("ev_current_limit", "number", "max_charging_speed"),
        ("ev_power", "sensor", None),
        ("ev_connected", "sensor", "evcc_state"),
        ("ev_energy", "sensor", None),
    ):
        eid = m.config.get(key)
        if key == "ev_energy" and not eid and not m.config["goal_kwh"]:
            continue
        if not eid or not eid.startswith(domain+"."):
            return False
        entry = registry.async_get(eid)
        if not entry or entry.platform != "smappee_ev" or not entry.device_id:
            return False
        if translation and entry.translation_key != translation:
            return False
        device = device or entry.device_id
        if entry.device_id != device:
            return False
    return True


class EVDriver:
    def __init__(self, m):
        self.m = m
        self.original = None

    def identity(self):
        return [self.m.config.get(k) for k in KEYS]

    def current(self):
        state = self.m.state("ev_current_limit")
        if state and state.attributes.get("unit_of_measurement") == "A":
            return finite(state.state)
        return None

    def valid(self, amps):
        state = self.m.state("ev_current_limit")
        if not state or self.current() is None:
            return False
        low, high, step = (finite(state.attributes.get(k)) for k in ("min","max","step"))
        if low is None or high is None or not step or step <= 0:
            return False
        steps = (amps-low)/step
        return low <= amps <= high and abs(steps-round(steps)) < 1e-6

    def ready(self):
        switch = self.m.state("ev_switch")
        c = self.m.config
        cap = int(c["ev_limit_w"]//c["watts_amp"])
        return (validate_connector(self.m) and switch is not None and switch.state in ("on","off")
                and self.m.state("ev_connected") is not None
                and self.m.state("ev_connected").state in ("A","B","C","D")
                and cap >= c["min_amp"] and self.valid(c["min_amp"]) and self.valid(cap)
                and self.m.number("ev_power",POWER) is not None)

    async def call(self, domain, action, key, **data):
        await self.m.hass.services.async_call(domain, action,
            dict(entity_id=self.m.config[key], **data), blocking=True)

    async def set_limit(self, amps):
        if not self.valid(amps):
            raise ValueError("Limite EV hors plage")
        if self.current()!=amps:
            await self.call("number","set_value","ev_current_limit",value=amps)
            while self.current()!=amps:
                await asyncio.sleep(.25)

    async def charge(self, amps, armed):
        if not validate_connector(self.m):
            raise ValueError("Connecteur Smappee non vérifié")
        async with asyncio.timeout(25):
            if amps:
                if (amps < self.m.config["min_amp"] or amps*self.m.config["watts_amp"]>self.m.config["ev_limit_w"]
                        or self.m.state("ev_connected").state not in ("B","C","D")):
                    raise ValueError("Consigne EV invalide")
                await self.set_limit(amps)
                if not armed():
                    raise ValueError("Arrêt demandé")
            target = "on" if amps else "off"
            power = self.m.number("ev_power", POWER)
            sw = self.m.state("ev_switch")
            changed = not sw or sw.state!=target or (not amps and (power is None or power>50))
            previous = self.m.state("ev_power")
            reported = getattr(previous,"last_reported",getattr(previous,"last_updated",None))
            if changed:
                await self.call("switch","turn_"+target,"ev_switch")
            while True:
                if amps and not armed():
                    raise ValueError("Arrêt demandé")
                sw = self.m.state("ev_switch")
                state = self.m.state("ev_power")
                power = self.m.number("ev_power",POWER)
                if sw and sw.state==target and power is not None and state:
                    observed = getattr(state,"last_reported",state.last_updated)
                    if changed and reported and observed <= reported:
                        await asyncio.sleep(.5)
                        continue
                    age = (datetime.now(UTC)-observed).total_seconds()
                    if 0<=age<=self.m.config["stale_s"] and (power>50 if amps else 0<=power<=50):
                        return
                await asyncio.sleep(.5)

    async def restore(self):
        # Never resume a previous charge automatically.
        await self.charge(0,lambda:False)
        if self.original is not None:
            async with asyncio.timeout(8):
                await self.set_limit(self.original)
