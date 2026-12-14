import json
import os
import random
import re
import signal
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import discord
import socketio
from discord import SyncWebhook
from dotenv import load_dotenv

from faloopApiLogin import BASE_URL, SESSION_HEADERS, authenticate

load_dotenv()

SCRIPT_DIR = Path(__file__).resolve().parent
SOCKETIO_PATH = "/messaging/socket.io/"
NAMESPACE = "/legacy"

# --- Static FFXIV Reference Data (matches Faloop's snake_case slugs 1-to-1) ---

DATA_CENTERS = {
    "elemental": ("JP", ["Aegis", "Atomos", "Carbuncle", "Garuda", "Gungnir", "Kujata", "Tonberry", "Typhon"]),
    "gaia": ("JP", ["Alexander", "Bahamut", "Durandal", "Fenrir", "Ifrit", "Ridill", "Tiamat", "Ultima"]),
    "mana": ("JP", ["Anima", "Asura", "Chocobo", "Hades", "Ixion", "Masamune", "Pandaemonium", "Titan"]),
    "meteor": ("JP", ["Belias", "Mandragora", "Ramuh", "Shinryu", "Unicorn", "Valefor", "Yojimbo", "Zeromus"]),
    "aether": ("NA", ["Adamantoise", "Cactuar", "Faerie", "Gilgamesh", "Jenova", "Midgardsormr", "Sargatanas", "Siren"]),
    "primal": ("NA", ["Behemoth", "Excalibur", "Exodus", "Famfrit", "Hyperion", "Lamia", "Leviathan", "Ultros"]),
    "crystal": ("NA", ["Balmung", "Brynhildr", "Coeurl", "Diabolos", "Goblin", "Malboro", "Mateus", "Zalera"]),
    "dynamis": ("NA", ["Cuchulainn", "Golem", "Halicarnassus", "Kraken", "Maduin", "Marilith", "Rafflesia", "Seraph"]),
    "chaos": ("EU", ["Cerberus", "Louisoix", "Moogle", "Omega", "Phantom", "Ragnarok", "Sagittarius", "Spriggan"]),
    "light": ("EU", ["Alpha", "Lich", "Odin", "Phoenix", "Raiden", "Shiva", "Twintania", "Zodiark"]),
    "materia": ("OCE", ["Bismarck", "Ravana", "Sephirot", "Sophia", "Zurvan"]),
}

WORLDS_BY_SLUG = {
    world_name.lower(): {"name": world_name, "dc": dc_slug, "region": region}
    for dc_slug, (region, world_names) in DATA_CENTERS.items()
    for world_name in world_names
}

# zone_slug -> (territory_id, display_name, expansion_key)
ZONES_BY_SLUG = {
    # A Realm Reborn
    "middle_la_noscea": (134, "Middle La Noscea", "arr"),
    "lower_la_noscea": (135, "Lower La Noscea", "arr"),
    "eastern_la_noscea": (137, "Eastern La Noscea", "arr"),
    "western_la_noscea": (138, "Western La Noscea", "arr"),
    "upper_la_noscea": (139, "Upper La Noscea", "arr"),
    "western_thanalan": (140, "Western Thanalan", "arr"),
    "central_thanalan": (141, "Central Thanalan", "arr"),
    "eastern_thanalan": (145, "Eastern Thanalan", "arr"),
    "southern_thanalan": (146, "Southern Thanalan", "arr"),
    "northern_thanalan": (147, "Northern Thanalan", "arr"),
    "central_shroud": (148, "Central Shroud", "arr"),
    "east_shroud": (152, "East Shroud", "arr"),
    "south_shroud": (153, "South Shroud", "arr"),
    "north_shroud": (154, "North Shroud", "arr"),
    "coerthas_central_highlands": (155, "Coerthas Central Highlands", "arr"),
    "mor_dhona": (156, "Mor Dhona", "arr"),
    "outer_la_noscea": (180, "Outer La Noscea", "arr"),
    # Heavensward
    "coerthas_western_highlands": (397, "Coerthas Western Highlands", "hw"),
    "the_dravanian_forelands": (398, "The Dravanian Forelands", "hw"),
    "the_dravanian_hinterlands": (399, "The Dravanian Hinterlands", "hw"),
    "the_churning_mists": (400, "The Churning Mists", "hw"),
    "the_sea_of_clouds": (401, "The Sea of Clouds", "hw"),
    "azys_lla": (402, "Azys Lla", "hw"),
    # Stormblood
    "the_fringes": (612, "The Fringes", "sb"),
    "the_ruby_sea": (613, "The Ruby Sea", "sb"),
    "yanxia": (614, "Yanxia", "sb"),
    "the_peaks": (620, "The Peaks", "sb"),
    "the_lochs": (621, "The Lochs", "sb"),
    "the_azim_steppe": (622, "The Azim Steppe", "sb"),
    # Shadowbringers
    "lakeland": (813, "Lakeland", "shb"),
    "kholusia": (814, "Kholusia", "shb"),
    "amh_araeng": (815, "Amh Araeng", "shb"),
    "il_mheg": (816, "Il Mheg", "shb"),
    "the_raktika_greatwood": (817, "The Rak'tika Greatwood", "shb"),
    "the_tempest": (818, "The Tempest", "shb"),
    # Endwalker
    "labyrinthos": (956, "Labyrinthos", "ew"),
    "thavnair": (957, "Thavnair", "ew"),
    "garlemald": (958, "Garlemald", "ew"),
    "mare_lamentorum": (959, "Mare Lamentorum", "ew"),
    "ultima_thule": (960, "Ultima Thule", "ew"),
    "elpis": (961, "Elpis", "ew"),
    # Dawntrail
    "urqopacha": (1187, "Urqopacha", "dt"),
    "kozamauka": (1188, "Kozama'uka", "dt"),
    "yak_tel": (1189, "Yak T'el", "dt"),
    "shaaloani": (1190, "Shaaloani", "dt"),
    "heritage_found": (1191, "Heritage Found", "dt"),
    "living_memory": (1192, "Living Memory", "dt"),
}

ZONES_BY_ID = {zid: (slug, name, exp) for slug, (zid, name, exp) in ZONES_BY_SLUG.items()}

# All 47 S-Rank mobs: mob_slug -> (display_name, default_zone_slug)
S_RANKS = {
    # ARR
    "laideronnette": ("Laideronnette", "central_shroud"),
    "wulgaru": ("Wulgaru", "east_shroud"),
    "mindflayer": ("Mindflayer", "south_shroud"),
    "thousand_cast_theda": ("Thousand-cast Theda", "north_shroud"),
    "zona_seeker": ("Zona Seeker", "western_thanalan"),
    "brontes": ("Brontes", "central_thanalan"),
    "lampalagua": ("Lampalagua", "eastern_thanalan"),
    "nunyunuwi": ("Nunyunuwi", "southern_thanalan"),
    "minhocao": ("Minhocao", "northern_thanalan"),
    "croque_mitaine": ("Croque-mitaine", "middle_la_noscea"),
    "croakadile": ("Croakadile", "lower_la_noscea"),
    "the_garlok": ("The Garlok", "eastern_la_noscea"),
    "bonnacon": ("Bonnacon", "western_la_noscea"),
    "nandi": ("Nandi", "upper_la_noscea"),
    "chernobog": ("Chernobog", "outer_la_noscea"),
    "safat": ("Safat", "coerthas_central_highlands"),
    "agrippa_the_mighty": ("Agrippa the Mighty", "mor_dhona"),
    # HW
    "kaiser_behemoth": ("Kaiser Behemoth", "coerthas_western_highlands"),
    "senmurv": ("Senmurv", "the_dravanian_forelands"),
    "the_pale_rider": ("The Pale Rider", "the_dravanian_hinterlands"),
    "gandarewa": ("Gandarewa", "the_churning_mists"),
    "bird_of_paradise": ("Bird of Paradise", "the_sea_of_clouds"),
    "leucrotta": ("Leucrotta", "azys_lla"),
    # SB
    "okina": ("Okina", "the_ruby_sea"),
    "gamma": ("Gamma", "yanxia"),
    "orghana": ("Orghana", "the_azim_steppe"),
    "udumbara": ("Udumbara", "the_fringes"),
    "bone_crawler": ("Bone Crawler", "the_peaks"),
    "salt_and_light": ("Salt and Light", "the_lochs"),
    # ShB
    "aglaope": ("Aglaope", "il_mheg"),
    "ixtab": ("Ixtab", "the_raktika_greatwood"),
    "gunitt": ("Gunitt", "the_tempest"),
    "tarchia": ("Tarchia", "amh_araeng"),
    "tyger": ("Tyger", "lakeland"),
    "forgiven_pedantry": ("Forgiven Pedantry", "kholusia"),
    # EW
    "burfurlur_the_canny": ("Burfurlur the Canny", "labyrinthos"),
    "sphatika": ("Sphatika", "thavnair"),
    "armstrong": ("Armstrong", "garlemald"),
    "ruminator": ("Ruminator", "mare_lamentorum"),
    "ophioneus": ("Ophioneus", "elpis"),
    "narrow_rift": ("Narrow-rift", "ultima_thule"),
    # DT
    "kirlirger_the_abhorrent": ("Kirlirger the Abhorrent", "urqopacha"),
    "ihnuxokiy": ("Ihnuxokiy", "kozamauka"),
    "neyoozoteel": ("Neyoozoteel", "yak_tel"),
    "sansheya": ("Sansheya", "shaaloani"),
    "atticus_the_primogenitor": ("Atticus the Primogenitor", "heritage_found"),
    "the_forecaster": ("The Forecaster", "living_memory"),
}

# --- Environment & Role Config ---

USERNAME = (os.getenv("FALOOP_USERNAME") or "").strip()
PASSWORD = (os.getenv("FALOOP_PASSWORD") or "").strip()
WEBHOOK_URL = (os.getenv("FALOOP_WEBHOOK") or "").strip()
NOTIFY_DEATH_WITHOUT_SPAWN = (os.getenv("NOTIFY_DEATH_WITHOUT_SPAWN") or "false").strip().lower() in ("1", "true", "yes")

# Optional comma-separated DC filter (e.g. "light,chaos"); empty = allow all DCs received on the account
ALLOWED_DCS = {
    dc.strip().lower()
    for dc in (os.getenv("ALLOWED_DATACENTERS") or "").split(",")
    if dc.strip()
}

ROLE_CONFIG_BY_DC = {
    "light": {
        "srank": os.getenv("SRANK_ROLE_ID"),
        "arr": os.getenv("ARR_SRANK"),
        "hw": os.getenv("HW_SRANK"),
        "sb": os.getenv("SB_SRANK"),
        "shb": os.getenv("SHB_SRANK"),
        "ew": os.getenv("EW_SRANK"),
        "dt": os.getenv("DT_SRANK"),
    },
    "chaos": {
        "srank": os.getenv("CSRANK_ROLE_ID"),
        "arr": os.getenv("C_ARR_SRANK"),
        "hw": os.getenv("C_HW_SRANK"),
        # Backwards compatible with the legacy typo C_SB_SRNAK if still present in .env
        "sb": os.getenv("C_SB_SRANK") or os.getenv("C_SB_SRNAK"),
        "shb": os.getenv("C_SHB_SRANK"),
        "ew": os.getenv("C_EW_SRANK"),
        "dt": os.getenv("C_DT_SRANK"),
    },
}


def load_poi_coords() -> dict[int, tuple[str, str]]:
    """Loads Faloop zonePoiId -> (x, y) map from faloop_pois.json (covers ARR through Dawntrail)."""
    poi_file = SCRIPT_DIR / "faloop_pois.json"
    if not poi_file.exists():
        return {}
    with open(poi_file, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return {int(pid): (str(info["x"]), str(info["y"])) for pid, info in raw.items()}


POI_COORDS = load_poi_coords()


def parse_timestamp_unix(ts: str | int | float | None) -> int:
    if isinstance(ts, (int, float)):
        val = int(ts)
        return val // 1000 if val > 10_000_000_000 else val
    if isinstance(ts, str) and ts.strip():
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)
            return int(dt.timestamp())
        except ValueError:
            pass
    return int(time.time())


def parse_location_string(loc: str | None) -> tuple[str, str] | None:
    if not loc or not isinstance(loc, str):
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*[, ]\s*(\d+(?:\.\d+)?)", loc)
    if not m:
        return None
    return m.group(1), m.group(2)


def get_coords(pos_id: int | None, zone_id: int | None, location_str: str | None = None) -> tuple[str, str]:
    """Resolves (x, y) from faloop_pois.json, free-text location, or legacy hunts.db fallback."""
    if pos_id:
        if pos_id in POI_COORDS:
            return POI_COORDS[pos_id]
        if isinstance(zone_id, int) and zone_id > 0:
            db_path = SCRIPT_DIR / "hunts.db"
            if db_path.exists():
                try:
                    with sqlite3.connect(str(db_path)) as conn:
                        row = conn.execute(
                            "SELECT coords FROM zone_positions WHERE posId = ? AND zoneId = ?",
                            (pos_id, zone_id),
                        ).fetchone()
                        if row and row[0]:
                            parts = [p.strip() for p in row[0].split(",")]
                            if len(parts) == 2:
                                return parts[0], parts[1]
                except sqlite3.Error as exc:
                    print(f"[SQLite] Coordinate lookup failed: {exc}", flush=True)

    parsed_loc = parse_location_string(location_str)
    if parsed_loc:
        return parsed_loc
    return "0", "0"


def build_role_mentions(dc_slug: str, exp_key: str) -> str:
    dc_roles = ROLE_CONFIG_BY_DC.get(dc_slug) or ROLE_CONFIG_BY_DC["light"]
    mentions = []
    if dc_roles.get("srank"):
        mentions.append(f"<@&{dc_roles['srank']}>")
    if exp_key and dc_roles.get(exp_key):
        mentions.append(f"<@&{dc_roles[exp_key]}>")
    return " ".join(mentions)


class FaloopDiscordBot:
    def __init__(self, webhook: SyncWebhook | None) -> None:
        self.webhook = webhook
        self._lock = threading.Lock()
        # (mob_slug, world_slug, instance) -> active spawn state dict
        self.active_spawns: dict[tuple[str, str, int], dict] = {}
        # Recent death dedup: (mob_slug, world_slug, instance, killed_unix) -> seen_mono
        self.seen_deaths: dict[tuple[str, str, int, int], float] = {}

    def handle_message(self, data: dict) -> None:
        if not isinstance(data, dict):
            return

        event_type = data.get("type")
        sub_type = data.get("subType")
        event_data = data.get("data")

        if event_type == "ping":
            return

        if event_type == "mob" and sub_type == "report" and isinstance(event_data, dict):
            self._handle_mob_report(event_data)
        elif event_type == "mobworldkill" and sub_type == "recentAdd" and isinstance(event_data, dict):
            self._handle_mobworldkill(event_data)

    def _extract_common(self, mob_slug: str, world_slug: str, zone_slug: str | None) -> dict | None:
        if mob_slug not in S_RANKS:
            return None
        world_info = WORLDS_BY_SLUG.get(world_slug)
        if not world_info:
            return None
        if ALLOWED_DCS and world_info["dc"] not in ALLOWED_DCS:
            return None

        mob_name, default_zone_slug = S_RANKS[mob_slug]
        resolved_zone_slug = zone_slug if zone_slug in ZONES_BY_SLUG else default_zone_slug
        zone_id, zone_name, exp_key = ZONES_BY_SLUG[resolved_zone_slug]

        return {
            "mob_slug": mob_slug,
            "mob_name": mob_name,
            "world_slug": world_slug,
            "world_name": world_info["name"],
            "dc": world_info["dc"],
            "region": world_info["region"],
            "zone_slug": resolved_zone_slug,
            "zone_id": zone_id,
            "zone_name": zone_name,
            "exp_key": exp_key,
        }

    def _handle_mob_report(self, event_data: dict) -> None:
        action = event_data.get("action")
        nested_id = event_data.get("id") if isinstance(event_data.get("id"), dict) else {}
        inner = event_data.get("data") if isinstance(event_data.get("data"), dict) else {}

        mob_slug = (nested_id.get("mobId") or event_data.get("mobId2") or "").strip().lower()
        world_slug = (nested_id.get("worldId") or event_data.get("worldId2") or "").strip().lower()
        instance = int(nested_id.get("zoneInstance") or event_data.get("zoneInstance") or 0)
        zone_slug = inner.get("zoneId2") or nested_id.get("zoneId")

        meta = self._extract_common(mob_slug, world_slug, zone_slug)
        if meta is None:
            return

        if action == "spawn":
            pos_id = self._extract_poi_id(inner)
            location_str = inner.get("location")
            spawn_ts = parse_timestamp_unix(inner.get("timestamp"))
            is_scheduled = bool(inner.get("isScheduled"))
            schedule_delay = inner.get("scheduleDelay")
            self.on_spawn(meta, instance, pos_id, location_str, spawn_ts, is_scheduled, schedule_delay)

        elif action == "spawn_location":
            pos_id = self._extract_poi_id(inner)
            location_str = inner.get("location")
            self.on_spawn_location(meta, instance, pos_id, location_str)

        elif action == "spawn_release":
            release_ts = parse_timestamp_unix(inner.get("timestamp"))
            self.on_spawn_release(meta, instance, release_ts)

        elif action == "spawn_false":
            self.on_spawn_false(meta, instance)

        elif action == "death":
            # Ignore "Report Sniped" clicks (snipedNum set, no actual death timestamp)
            if inner.get("snipedNum") is not None or not inner.get("startedAt"):
                print(
                    f"[SNIPE IGNORED] [{meta['dc'].upper()}] {meta['world_name']} - {meta['mob_name']} "
                    f"(snipedNum={inner.get('snipedNum')})",
                    flush=True,
                )
                return
            killed_ts = parse_timestamp_unix(inner.get("startedAt"))
            self.on_death(meta, instance, killed_ts)

    def _handle_mobworldkill(self, event_data: dict) -> None:
        if event_data.get("isFailed"):
            return
        mob_slug = (event_data.get("mobId2") or event_data.get("mobId") or "").strip().lower()
        world_slug = (event_data.get("worldId2") or event_data.get("worldId") or "").strip().lower()
        instance = int(event_data.get("zoneInstance") or 0)
        zone_slug = event_data.get("zoneId2")

        meta = self._extract_common(mob_slug, world_slug, zone_slug)
        if meta is None or not event_data.get("killedAt"):
            return

        killed_ts = parse_timestamp_unix(event_data.get("killedAt"))
        self.on_death(meta, instance, killed_ts)

    @staticmethod
    def _extract_poi_id(inner: dict) -> int | None:
        pois = inner.get("zonePoiIds")
        if isinstance(pois, list) and pois:
            try:
                return int(pois[0])
            except (TypeError, ValueError):
                pass
        poi = inner.get("zonePoiId")
        if poi is not None:
            try:
                return int(poi)
            except (TypeError, ValueError):
                pass
        return None

    def _build_spawn_payload(self, state: dict, status_override: str | None = None) -> tuple[str, discord.Embed]:
        meta = state["meta"]
        instance = state["instance"]
        x, y = state["x"], state["y"]
        spawn_ts = state["spawn_ts"]
        is_scheduled = state.get("is_scheduled", False)
        schedule_delay = state.get("schedule_delay")

        inst_suffix = f" (Instance {instance})" if instance else ""
        mentions = build_role_mentions(meta["dc"], meta["exp_key"])
        prefix = f"{mentions} " if mentions else ""
        map_url = f"https://api.ffxivsonar.com/render/map?zoneid={meta['zone_id']}&flagx={x}&flagy={y}"

        if status_override == "killed":
            embed = discord.Embed(
                title=f"~~{meta['world_name']} - {meta['mob_name']}{inst_suffix} - x {x} y {y}~~",
                color=0xB83535,
            )
            embed.add_field(name="~~Zone~~", value=f"~~{meta['zone_name']}~~", inline=False)
            embed.add_field(name="~~Teleporter~~", value=f"~~/ctp {x} {y} : {meta['zone_name']}~~", inline=False)
            content = (
                f"~~{prefix}on **[{meta['world_name']}]** - **{meta['mob_name']}**{inst_suffix} "
                f"spawned <t:{spawn_ts}:R>~~ **Killed**"
            )
            return content, embed

        if status_override == "false":
            embed = discord.Embed(
                title=f"~~{meta['world_name']} - {meta['mob_name']}{inst_suffix}~~",
                color=0x6B7280,
            )
            embed.add_field(name="Status", value="Reported as **False Spawn**", inline=False)
            content = (
                f"~~{prefix}on **[{meta['world_name']}]** - **{meta['mob_name']}**{inst_suffix} "
                f"spawned <t:{spawn_ts}:R>~~ **False Spawn**"
            )
            return content, embed

        embed = discord.Embed(
            title=f"{meta['world_name']} - {meta['mob_name']}{inst_suffix} - x {x} y {y}",
            color=0xE1E100,
        )
        embed.add_field(name="Zone", value=meta["zone_name"], inline=False)
        embed.add_field(name="Teleporter", value=f"/ctp {x} {y} : {meta['zone_name']}", inline=False)
        if is_scheduled:
            delay_note = f"Releasing in {schedule_delay}s" if schedule_delay else "Scheduled for manual release"
            embed.add_field(name="Relay", value=delay_note, inline=False)
        embed.set_image(url=map_url)

        content = (
            f"{prefix}on **[{meta['world_name']}]** - **{meta['mob_name']}**{inst_suffix}, "
            f"spawned <t:{spawn_ts}:R>"
        )
        return content, embed

    def on_spawn(
        self,
        meta: dict,
        instance: int,
        pos_id: int | None,
        location_str: str | None,
        spawn_ts: int,
        is_scheduled: bool,
        schedule_delay: int | None,
    ) -> None:
        key = (meta["mob_slug"], meta["world_slug"], instance)
        x, y = get_coords(pos_id, meta["zone_id"], location_str)

        with self._lock:
            if key in self.active_spawns:
                print(
                    f"[SPAWN DUP] [{meta['dc'].upper()}] {meta['world_name']} - {meta['mob_name']} "
                    f"(inst {instance}) already tracked",
                    flush=True,
                )
                return

            state = {
                "meta": meta,
                "instance": instance,
                "x": x,
                "y": y,
                "spawn_ts": spawn_ts,
                "is_scheduled": is_scheduled,
                "schedule_delay": schedule_delay,
                "message_id": None,
            }
            self.active_spawns[key] = state

        print(
            f"[SPAWN] [{meta['dc'].upper()}] {meta['world_name']} - {meta['mob_name']} "
            f"(inst {instance}) @ {meta['zone_name']} ({x}, {y})",
            flush=True,
        )

        if self.webhook is None:
            return

        content, embed = self._build_spawn_payload(state)
        try:
            msg = self.webhook.send(content=content, embed=embed, wait=True)
            with self._lock:
                if key in self.active_spawns:
                    self.active_spawns[key]["message_id"] = msg.id
        except Exception as exc:
            print(f"[WEBHOOK] Spawn send failed: {exc}", flush=True)
            with self._lock:
                self.active_spawns.pop(key, None)

    def on_spawn_location(self, meta: dict, instance: int, pos_id: int | None, location_str: str | None) -> None:
        key = (meta["mob_slug"], meta["world_slug"], instance)
        x, y = get_coords(pos_id, meta["zone_id"], location_str)
        if x == "0" and y == "0":
            return

        with self._lock:
            state = self.active_spawns.get(key)
            if not state or (state["x"] == x and state["y"] == y):
                return
            state["x"] = x
            state["y"] = y
            msg_id = state.get("message_id")
            state_copy = dict(state)

        print(
            f"[LOCATION UPDATE] [{meta['dc'].upper()}] {meta['world_name']} - {meta['mob_name']} "
            f"(inst {instance}) -> ({x}, {y})",
            flush=True,
        )

        if self.webhook and msg_id:
            content, embed = self._build_spawn_payload(state_copy)
            try:
                self.webhook.edit_message(msg_id, content=content, embed=embed)
            except Exception as exc:
                print(f"[WEBHOOK] Location edit failed: {exc}", flush=True)

    def on_spawn_release(self, meta: dict, instance: int, release_ts: int) -> None:
        key = (meta["mob_slug"], meta["world_slug"], instance)
        with self._lock:
            state = self.active_spawns.get(key)
            if not state or not state.get("is_scheduled"):
                return
            state["is_scheduled"] = False
            state["schedule_delay"] = None
            state["spawn_ts"] = release_ts
            msg_id = state.get("message_id")
            state_copy = dict(state)

        print(
            f"[SPAWN RELEASED] [{meta['dc'].upper()}] {meta['world_name']} - {meta['mob_name']} (inst {instance})",
            flush=True,
        )

        if self.webhook and msg_id:
            content, embed = self._build_spawn_payload(state_copy)
            try:
                self.webhook.edit_message(msg_id, content=content, embed=embed)
            except Exception as exc:
                print(f"[WEBHOOK] Release edit failed: {exc}", flush=True)

    def on_spawn_false(self, meta: dict, instance: int) -> None:
        key = (meta["mob_slug"], meta["world_slug"], instance)
        with self._lock:
            state = self.active_spawns.pop(key, None)

        if not state:
            return

        print(
            f"[FALSE SPAWN] [{meta['dc'].upper()}] {meta['world_name']} - {meta['mob_name']} (inst {instance})",
            flush=True,
        )

        msg_id = state.get("message_id")
        if self.webhook and msg_id:
            content, embed = self._build_spawn_payload(state, status_override="false")
            try:
                self.webhook.edit_message(msg_id, content=content, embed=embed)
            except Exception as exc:
                print(f"[WEBHOOK] False-spawn edit failed: {exc}", flush=True)

    def on_death(self, meta: dict, instance: int, killed_ts: int) -> None:
        key = (meta["mob_slug"], meta["world_slug"], instance)
        dedup_key = (meta["mob_slug"], meta["world_slug"], instance, killed_ts)
        now_mono = time.monotonic()

        with self._lock:
            # Prune old dedup entries > 10 minutes
            expired = [k for k, t in self.seen_deaths.items() if now_mono - t > 600]
            for k in expired:
                del self.seen_deaths[k]

            if dedup_key in self.seen_deaths:
                return
            self.seen_deaths[dedup_key] = now_mono
            state = self.active_spawns.pop(key, None)

        inst_suffix = f" (Instance {instance})" if instance else ""
        if state is None:
            print(
                f"[DEATH (no active spawn)] [{meta['dc'].upper()}] {meta['world_name']} - "
                f"{meta['mob_name']}{inst_suffix} @ <t:{killed_ts}:f>",
                flush=True,
            )
            if self.webhook and NOTIFY_DEATH_WITHOUT_SPAWN:
                try:
                    self.webhook.send(
                        f"S-Rank **{meta['mob_name']}** on **[{meta['world_name']}]**{inst_suffix} died <t:{killed_ts}:R>"
                    )
                except Exception as exc:
                    print(f"[WEBHOOK] Standalone death send failed: {exc}", flush=True)
            return

        print(
            f"[DEATH] [{meta['dc'].upper()}] {meta['world_name']} - {meta['mob_name']}{inst_suffix} killed",
            flush=True,
        )

        if self.webhook is None:
            return

        msg_id = state.get("message_id")
        if msg_id:
            content, embed = self._build_spawn_payload(state, status_override="killed")
            try:
                self.webhook.edit_message(msg_id, content=content, embed=embed)
            except Exception as exc:
                print(f"[WEBHOOK] Death edit failed: {exc}", flush=True)

        try:
            self.webhook.send(
                f"S-Rank **{meta['mob_name']}** on **[{meta['world_name']}]**{inst_suffix} died (<t:{killed_ts}:f>)"
            )
        except Exception as exc:
            print(f"[WEBHOOK] Death message send failed: {exc}", flush=True)


def run_forever() -> None:
    if not USERNAME or not PASSWORD:
        raise SystemExit("Error: FALOOP_USERNAME and FALOOP_PASSWORD must be set in .env")
    if not WEBHOOK_URL:
        raise SystemExit("Error: FALOOP_WEBHOOK must be set in .env")

    webhook = SyncWebhook.from_url(WEBHOOK_URL)
    bot = FaloopDiscordBot(webhook)
    stop_event = threading.Event()

    def handle_sig(*_):
        stop_event.set()

    signal.signal(signal.SIGINT, handle_sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_sig)

    backoff = 5.0
    max_backoff = 60.0

    while not stop_event.is_set():
        sio = socketio.Client(reconnection=False, logger=False, engineio_logger=False)
        connected_at = None

        @sio.on("connect", namespace=NAMESPACE)
        def on_connect():
            nonlocal connected_at
            connected_at = time.monotonic()
            print(f"[Socket.IO] Connected to {BASE_URL}{NAMESPACE} ({SOCKETIO_PATH})", flush=True)

        @sio.on("connect_error", namespace=NAMESPACE)
        def on_connect_error(err):
            print(f"[Socket.IO] Connection error: {err}", flush=True)

        @sio.on("disconnect", namespace=NAMESPACE)
        def on_disconnect(*args):
            print(f"[Socket.IO] Disconnected ({args[0] if args else 'closed'})", flush=True)

        @sio.on("message", namespace=NAMESPACE)
        def on_message(payload):
            try:
                bot.handle_message(payload)
            except Exception as exc:
                print(f"[ERROR] Failed to process message: {exc}", flush=True)

        try:
            session_id, _, app_session = authenticate(USERNAME, PASSWORD)
            spawn_access = ((app_session.get("access") or {}).get("mobStatus") or {}).get("spawns") or {}
            print(
                f"[Auth] Logged in (userId={app_session.get('id')}, spawn_access_S={spawn_access.get('S')})",
                flush=True,
            )

            # Faloop's proxy rejects HTTP 101 WebSocket upgrades with 403, so use Engine.IO v4 long-polling.
            sio.connect(
                BASE_URL,
                socketio_path=SOCKETIO_PATH,
                namespaces=[NAMESPACE],
                headers=SESSION_HEADERS,
                auth={"sessionid": session_id},
                transports=["polling"],
                wait_timeout=15,
            )

            while sio.connected and not stop_event.is_set():
                stop_event.wait(timeout=1.0)

            if sio.connected:
                sio.disconnect()
        except Exception as exc:
            print(f"[Socket.IO] Session error: {exc}", flush=True)

        if stop_event.is_set():
            break

        if connected_at and (time.monotonic() - connected_at) > 30.0:
            backoff = 5.0

        sleep_sec = backoff + random.uniform(0.0, backoff * 0.25)
        print(f"[Socket.IO] Re-authenticating and reconnecting in {sleep_sec:.1f}s...", flush=True)
        stop_event.wait(timeout=sleep_sec)
        backoff = min(max_backoff, backoff * 2.0)

    print("Stopped cleanly.", flush=True)


if __name__ == "__main__":
    run_forever()
