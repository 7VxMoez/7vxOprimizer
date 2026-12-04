"""PUBG Mobile ``Active.sav`` (UE4 GVAS) parser and safe in-place patcher.

The file is a standard Unreal Engine 4 ``GVAS`` save.  The graphics settings
live in a ``SettingConfig_C`` object as tagged ``IntProperty`` values:

    LobbyRenderQuality, LobbyRenderStyle, LobbyFPS
    BattleRenderQuality, BattleRenderStyle, BattleFPS

We parse the complete property list, but we only ever rewrite the four bytes of
the requested integer values.  Every other byte is preserved byte-for-byte,
which is the safest possible serializer for this file.

If anything about the format is unexpected the parser raises :class:`SavError`
instead of guessing.  A save that cannot be parsed is never written.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass

MAGIC = b"GVAS"
CLASS_HINT = "SettingConfig"

QUALITY = {
    1: "Super Smooth",
    2: "Smooth",
    3: "Balanced",
    4: "HD",
    5: "HDR",
    6: "Ultra HD",
}

FPS = {
    3: ("Medium", 20),
    4: ("High", 30),
    5: ("Ultra", 40),
    6: ("Extreme", 60),
    7: ("Extreme+", 90),
    8: ("Ultra Extreme", 120),
}

STYLE = {
    1: "Classic",
    2: "Colorful",
    3: "Realistic",
    4: "Soft",
    5: "Movie",
}

TARGETS = (
    "LobbyRenderQuality",
    "LobbyRenderStyle",
    "LobbyFPS",
    "BattleRenderQuality",
    "BattleRenderStyle",
    "BattleFPS",
)

ALLOWED = {
    "LobbyRenderQuality": set(QUALITY),
    "BattleRenderQuality": set(QUALITY),
    "LobbyRenderStyle": set(STYLE),
    "BattleRenderStyle": set(STYLE),
    "LobbyFPS": set(FPS),
    "BattleFPS": set(FPS),
}


class SavError(Exception):
    """The file is not a safe, understood Active.sav."""


@dataclass
class PropertyTag:
    name: str
    type: str
    size: int
    start: int
    value_offset: int
    bool_value: int | None = None
    extra: object = None
    has_guid: bool = False


@dataclass
class SavFile:
    raw: bytes
    save_version: int
    package_version: int
    engine: tuple[int, int, int, int]
    branch: str
    class_name: str
    tags: list[PropertyTag]
    terminator_offset: int
    trailing: bytes

    @property
    def size(self) -> int:
        return len(self.raw)

    def tag(self, name: str) -> PropertyTag:
        for tag in self.tags:
            if tag.name == name:
                return tag
        raise SavError("Property %s is missing from the save." % name)

    def values(self) -> dict[str, int]:
        out = {}
        for name in TARGETS:
            tag = self.tag(name)
            if tag.type != "IntProperty" or tag.size != 4:
                raise SavError(
                    "Property %s is %s/%d bytes, expected IntProperty/4."
                    % (name, tag.type, tag.size)
                )
            out[name] = struct.unpack_from("<i", self.raw, tag.value_offset)[0]
        return out


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def need(self, count: int):
        if count < 0 or self.pos + count > len(self.data):
            raise SavError("Unexpected end of file at 0x%X." % self.pos)

    def read(self, count: int) -> bytes:
        self.need(count)
        chunk = self.data[self.pos:self.pos + count]
        self.pos += count
        return chunk

    def i32(self) -> int:
        self.need(4)
        value = struct.unpack_from("<i", self.data, self.pos)[0]
        self.pos += 4
        return value

    def u16(self) -> int:
        self.need(2)
        value = struct.unpack_from("<H", self.data, self.pos)[0]
        self.pos += 2
        return value

    def u32(self) -> int:
        self.need(4)
        value = struct.unpack_from("<I", self.data, self.pos)[0]
        self.pos += 4
        return value

    def i64(self) -> int:
        self.need(8)
        value = struct.unpack_from("<q", self.data, self.pos)[0]
        self.pos += 8
        return value

    def u8(self) -> int:
        self.need(1)
        value = self.data[self.pos]
        self.pos += 1
        return value

    def fstring(self) -> str:
        length = self.i32()
        if length == 0:
            return ""
        if length > 0:
            if length > 1_000_000:
                raise SavError("Implausible string length at 0x%X." % (self.pos - 4))
            raw = self.read(length)
            if raw.endswith(b"\x00"):
                raw = raw[:-1]
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError:
                return raw.decode("utf-8", "replace")
        # Unreal stores UTF-16 strings with a negative character count.
        count = -length
        if count > 1_000_000:
            raise SavError("Implausible string length at 0x%X." % (self.pos - 4))
        raw = self.read(count * 2)
        if raw.endswith(b"\x00\x00"):
            raw = raw[:-2]
        return raw.decode("utf-16-le", "replace")


def parse(data: bytes) -> SavFile:
    """Parse *data* and return a :class:`SavFile`; raise SavError if unsafe."""
    if not data:
        raise SavError("The Active.sav file is empty.")
    if len(data) < 16 or data[:4] != MAGIC:
        raise SavError(
            "This is not a UE4 GVAS save (missing 'GVAS' header). "
            "Active.sav may be from an unsupported game version."
        )

    r = _Reader(data)
    r.read(4)  # GVAS
    save_version = r.i32()
    package_version = r.i32()
    major = r.u16()
    minor = r.u16()
    patch = r.u16()
    changelist = r.u32()
    branch = r.fstring()
    custom_format = r.i32()
    custom_count = r.i32()
    if custom_format not in (0, 1, 2, 3):
        raise SavError("Unsupported GVAS custom-version format %d." % custom_format)
    if custom_count < 0 or custom_count > 1000:
        raise SavError("Implausible GVAS custom-version count %d." % custom_count)
    r.read(custom_count * 20)
    class_name = r.fstring()
    if CLASS_HINT.lower() not in class_name.lower():
        raise SavError(
            "This save contains '%s', not PUBG Mobile's SettingConfig object."
            % (class_name or "an unknown object")
        )

    tags: list[PropertyTag] = []
    terminator_offset = -1
    while True:
        start = r.pos
        name = r.fstring()
        if name == "None":
            terminator_offset = start
            break
        if not name:
            raise SavError("Empty property name at 0x%X." % start)
        typ = r.fstring()
        size = r.i64()
        if size < 0 or size > len(data):
            raise SavError(
                "Property %s at 0x%X has an implausible size (%d)."
                % (name, start, size)
            )

        bool_value = None
        extra = None
        if typ == "BoolProperty":
            bool_value = r.u8()
        elif typ == "StructProperty":
            extra = r.fstring()
        elif typ in ("ByteProperty", "EnumProperty"):
            extra = r.fstring()
        elif typ == "ArrayProperty":
            extra = r.fstring()
        elif typ == "SetProperty":
            extra = r.fstring()
        elif typ == "MapProperty":
            extra = (r.fstring(), r.fstring())
        elif typ in (
            "IntProperty", "Int8Property", "Int16Property", "Int64Property",
            "UInt16Property", "UInt32Property", "UInt64Property",
            "FloatProperty", "DoubleProperty", "StrProperty", "NameProperty",
            "TextProperty", "ObjectProperty", "SoftObjectProperty",
            "ClassProperty", "SoftClassProperty", "InterfaceProperty",
            "DelegateProperty", "MulticastDelegateProperty",
        ):
            pass
        else:
            raise SavError(
                "Unsupported property type '%s' for %s at 0x%X. "
                "Nothing was modified." % (typ or "?", name, start)
            )

        has_guid = bool(r.u8())
        if has_guid:
            r.read(16)
        value_offset = r.pos
        r.read(size)
        tags.append(PropertyTag(
            name=name, type=typ, size=size, start=start,
            value_offset=value_offset, bool_value=bool_value,
            extra=extra, has_guid=has_guid,
        ))

    if terminator_offset < 0:
        raise SavError("The property list has no None terminator.")

    trailing = data[r.pos:]
    if trailing and any(byte != 0 for byte in trailing):
        raise SavError(
            "The save has %d bytes of unrecognised trailing data. "
            "Refusing to modify it." % len(trailing)
        )

    target_tags = [tag for tag in tags if tag.name in TARGETS]
    found = {tag.name for tag in target_tags}
    if len(found) != len(target_tags):
        raise SavError("The save contains duplicate graphics properties.")
    missing = [name for name in TARGETS if name not in found]
    if missing:
        raise SavError(
            "The save is missing required graphics properties: %s. "
            "This game version is not supported." % ", ".join(missing)
        )

    for tag in target_tags:
        if tag.type != "IntProperty" or tag.size != 4:
            raise SavError(
                "Property %s is %s/%d bytes, expected IntProperty/4."
                % (tag.name, tag.type, tag.size)
            )

    return SavFile(
        raw=data,
        save_version=save_version,
        package_version=package_version,
        engine=(major, minor, patch, changelist),
        branch=branch,
        class_name=class_name,
        tags=tags,
        terminator_offset=terminator_offset,
        trailing=trailing,
    )


def values(data: bytes) -> dict[str, int]:
    return parse(data).values()


def validate_selection(values_map: dict[str, int]) -> None:
    for name, value in values_map.items():
        if name not in ALLOWED:
            raise SavError("Unknown graphics property %s." % name)
        if not isinstance(value, int) or value not in ALLOWED[name]:
            raise SavError("Value %r is not valid for %s." % (value, name))


def patch(data: bytes, values_map: dict[str, int]) -> bytes:
    """Return *data* with only the requested integer values changed.

    The caller's bytes are never mutated.  The result is parsed again and every
    changed byte is checked to be inside a requested 4-byte integer field.
    """
    validate_selection(values_map)
    sav = parse(data)
    out = bytearray(data)
    allowed_offsets = set()
    for name, value in values_map.items():
        tag = sav.tag(name)
        struct.pack_into("<i", out, tag.value_offset, value)
        allowed_offsets.update(range(tag.value_offset, tag.value_offset + 4))

    changed = {i for i, (a, b) in enumerate(zip(data, out)) if a != b}
    extra = changed - allowed_offsets
    if extra:
        raise SavError(
            "Internal patch check failed: unexpected byte changes at %s."
            % ", ".join("0x%X" % i for i in sorted(extra)[:6])
        )
    if len(out) != len(data):
        raise SavError("Internal patch check failed: file size changed.")

    result = bytes(out)
    after = parse(result).values()
    for name, value in values_map.items():
        if after[name] != value:
            raise SavError("Internal patch check failed: %s did not update." % name)
    return result


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def describe(values_map: dict[str, int]) -> str:
    """One-line human summary used by the UI and backup list."""
    def quality(key):
        value = values_map.get(key)
        return "%s (%s)" % (QUALITY.get(value, "Unknown"), value)

    def fps(key):
        value = values_map.get(key)
        name, target = FPS.get(value, ("Unknown", "?"))
        return "%s (%s / %s FPS)" % (name, value, target)

    def style(key):
        value = values_map.get(key)
        return "%s (%s)" % (STYLE.get(value, "Unknown"), value)

    return (
        "Lobby: %s · %s · %s  |  Battle: %s · %s · %s"
        % (
            quality("LobbyRenderQuality"), fps("LobbyFPS"),
            style("LobbyRenderStyle"), quality("BattleRenderQuality"),
            fps("BattleFPS"), style("BattleRenderStyle"),
        )
    )
