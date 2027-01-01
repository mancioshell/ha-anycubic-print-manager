"""Pure planning rules. Local wall times are interpreted in Home Assistant's zone."""

import math
import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

from .const import ACTIVE, FLAGS, GRACE
from .gcode import profile


def wall_time(text, zone):
    dt = datetime.fromisoformat(text)
    if "T" not in text and " " not in text:
        raise ValueError("Choose a local date and time.")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(zone))
        if dt.utcoffset() != dt.replace(fold=1).utcoffset():
            raise ValueError("Ambiguous or nonexistent local time.")
    return dt.timestamp()


def choose_preset(presets, temp, seconds, minutes):
    required = math.ceil(seconds / 60) + minutes + 60
    viable = [p for p in presets if p["temperature"] == temp and p["minutes"] >= required]
    if not viable:
        raise ValueError("No matching ACE preset covers preparation, print and 60 min reserve.")
    return min(viable, key=lambda p: p["minutes"])


def plan(item, params, user, now, zone, caps):
    if params.get("confirmed") is not True:
        raise ValueError("Confirm the physical checks before scheduling.")
    if not caps["compatible"]:
        raise ValueError("Unsupported Anycubic Cloud version.")
    if item["model"] != caps["model"] or abs(item["nozzle"] - caps["nozzle"]) > 0.001:
        raise ValueError("Wrong printer or nozzle.")
    minutes = params.get("minutes") or item["minutes"]
    if type(minutes) is not int or not 1 <= minutes <= 7 * 1440:
        raise ValueError("A valid print estimate is required.")
    mode = params.get("mode", "now")
    if mode not in ("now", "power", "print", "finish") or (mode == "power" and not caps["plug"]):
        raise ValueError("Invalid scheduling mode for this printer.")
    if mode == "now" and params.get("at"):
        raise ValueError("Clear the date to start immediately.")
    heat = params.get("heat_seconds", 0)
    material = profile(item["material"])
    if params.get("dry_by_material"):
        heat = caps.get("drying_minutes", {}).get(material, 0) * 60
        if not heat:
            raise ValueError("Configure a drying duration for this material first.")
    slot = params.get("slot")
    if type(heat) is not int or heat < 0 or heat > 86400 or (heat and heat < 60):
        raise ValueError("Drying must be disabled or at least one minute.")
    if caps["ace"]:
        if type(slot) is not int or not 1 <= slot <= 4:
            raise ValueError("Choose a primary ACE slot (1-4).")
    elif slot is not None or heat:
        raise ValueError("ACE controls are unavailable with an external spool.")
    temperature = caps["profiles"].get(profile(item["material"]), 0)
    preset = None
    if heat:
        if not temperature:
            raise ValueError("Set the verified drying temperature for this material in options.")
        preset = choose_preset(caps["presets"], temperature, heat, minutes)
    flags = {key: params.get(key, True) for key in FLAGS}
    if any(type(x) is not bool for x in flags.values()):
        raise ValueError("Expected boolean print options.")
    target = wall_time(params["at"], zone) if mode != "now" and params.get("at") else None
    if mode != "now" and not target:
        raise ValueError("Choose a date and time.")
    # 'print' is a not-before time. Allow five minutes for the cloud handshake.
    if mode == "finish":
        target -= minutes * 60
    timed = mode in ("print", "finish")
    start = now if mode == "now" else target - (heat + 300 if timed else 0)
    if mode != "now" and start <= now:
        raise ValueError("Not enough time for preparation. Choose a later time.")
    off = params.get("power_off", False)
    if type(off) is not bool or off and not caps["plug"]:
        raise ValueError("Automatic shutdown requires a dedicated switch.")
    rates = {}
    for key, maximum in (("price_kg", 10000), ("price_kwh", 1000), ("average_watts", 10000)):
        rate = params.get(key, caps.get("rates", {}).get(key, 0))
        if not isinstance(rate, (int, float)) or not 0 <= rate <= maximum:
            raise ValueError("Invalid cost input.")
        rates[key] = rate
    watts = rates["average_watts"]
    kwh = watts * (minutes * 60 + heat) / 3600000 if watts else None
    grams = item.get("grams")
    cost = costs(rates, grams, kwh, caps.get("currency", ""))
    return dict(
        id=secrets.token_hex(16),
        file_id=item["id"],
        name=item["name"],
        material=item["material"],
        nozzle=item["nozzle"],
        mode=mode,
        start=start,
        at=params.get("at"),
        not_before=target if timed else None,
        estimated_end=(target if timed else start + heat + 300) + minutes * 60,
        dry_by_material=bool(params.get("dry_by_material")),
        cost=cost,
        rates=rates,
        grams=grams,
        heat=heat,
        minutes=minutes,
        slot=slot,
        options=flags,
        preset=preset,
        power_off=off,
        user=user,
        phase="scheduled",
        changed=now,
        reason="",
        owned_power=False,
    )


def costs(rates, grams, kwh, currency):
    filament = round(grams * rates["price_kg"] / 1000, 2) if grams and rates["price_kg"] else None
    energy = (
        round(kwh * rates["price_kwh"], 2) if kwh is not None and rates["price_kwh"] else None
    )
    total = round(filament + energy, 2) if None not in (filament, energy) else None
    return dict(
        filament=filament,
        energy=energy,
        total=total,
        kwh=round(kwh, 5) if kwh is not None else None,
        currency=currency,
    )


def recovery(job, now):
    if not job or job["phase"] not in ACTIVE:
        return "idle"
    if job["phase"] != "scheduled":
        return "interrupted"
    if now - job["start"] >= GRACE:
        return "expired"
    return "prepare" if now >= job["start"] else "wait"
