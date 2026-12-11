"""The "7vx Optimized" Windows power plan.

The plan is a copy of a built-in Windows scheme (Ultimate Performance when
Windows offers it, otherwise High performance, otherwise Balanced) tuned with
documented ``powercfg`` settings for gaming while plugged in:

* processor minimum/maximum state 100 %, aggressive boost, max-performance EPP
* no core parking, active cooling
* no PCI Express link power saving, no USB selective suspend
* wireless adapter at maximum performance
* hard disk and sleep never turn off on AC

Battery (DC) values are left as the base plan has them, so a laptop on battery
does not drain unexpectedly.  Nothing needs administrator rights: Windows lets
the signed-in user create, tune, activate and delete their own power plans.
The plan that was active before is remembered so it can be restored, and the
7vx plan can be deleted at any time.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from typing import Callable

from ..core.utils import CREATE_NO_WINDOW, data_dir, load_json, save_json

PLAN_NAME = "7vx Optimized"
PLAN_DESCRIPTION = "Gaming power plan by 7vxOptimizer (tuned for when plugged in)."
STATE_FILE = "power_plan.json"

ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
HIGH = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
BASES = ((ULTIMATE, "Ultimate Performance"), (HIGH, "High performance"),
         (BALANCED, "Balanced"))

SUB_PROCESSOR = "54533251-82be-4824-96c1-47b60b740d00"
SUB_DISK = "0012ee47-9041-4b5d-9b77-535fba8b1442"
SUB_SLEEP = "238c9fa8-0aad-41ed-83f4-97be242c8f20"
SUB_PCIE = "501a4d13-42af-4429-9fd1-a8218c268e20"
SUB_USB = "2a737441-1930-4402-8d77-b2bebba308a3"
SUB_WIFI = "19cbb8fa-5279-450e-9fac-8a3d5fedd0c1"

GUID_RE = re.compile(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
                     r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12})")
SCHEME_RE = re.compile(r"GUID:\s*([0-9a-fA-F-]{36})\s*\(([^)]*)\)")
HEX_RE = re.compile(r"0x([0-9a-fA-F]+)")


class PowerPlanError(Exception):
    """A friendly power-plan error."""


@dataclass(frozen=True)
class PlanSetting:
    key: str
    label: str
    subgroup: str
    setting: str
    ac_value: int
    shown: str


SETTINGS: tuple[PlanSetting, ...] = (
    PlanSetting("cpu_min", "Minimum processor state", SUB_PROCESSOR,
                "893dee8e-2bef-41e0-89c6-b55d0929964c", 100, "100 %"),
    PlanSetting("cpu_max", "Maximum processor state", SUB_PROCESSOR,
                "bc5038f7-23e0-4960-96da-33abaf5935ec", 100, "100 %"),
    PlanSetting("boost", "Processor boost mode", SUB_PROCESSOR,
                "be337238-0d82-4146-a960-4f3749d470c7", 2, "Aggressive"),
    PlanSetting("epp", "Energy performance preference", SUB_PROCESSOR,
                "36687f9e-e3a5-4dbf-b1dc-15eb381c6863", 0, "Max performance"),
    PlanSetting("parking", "Core parking (min cores)", SUB_PROCESSOR,
                "0cc5b647-c1df-4637-891a-dec35c318583", 100, "All cores on"),
    PlanSetting("cooling", "System cooling policy", SUB_PROCESSOR,
                "94d3a615-a899-4ac5-ae2b-e4d8f634367f", 1, "Active"),
    PlanSetting("pcie", "PCI Express link power saving", SUB_PCIE,
                "ee12f906-d277-404b-b6da-e5fa1a576df5", 0, "Off"),
    PlanSetting("usb", "USB selective suspend", SUB_USB,
                "48e6b7a6-50f5-4782-a5d4-53bb8f07e226", 0, "Off"),
    PlanSetting("wifi", "Wireless adapter power", SUB_WIFI,
                "12bbebe6-58d6-4636-95bb-3217ef867c1a", 0, "Max performance"),
    PlanSetting("disk", "Turn off hard disk", SUB_DISK,
                "6738e2c4-e8a5-4a42-b16a-e040e769756e", 0, "Never"),
    PlanSetting("sleep", "Sleep after", SUB_SLEEP,
                "29f6c1db-86da-48c5-9fdb-f2b67b1f44da", 0, "Never"),
)

Progress = Callable[[str], None] | None


def _run(args: list[str], timeout: int = 20) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powercfg", *args], capture_output=True, text=True, errors="replace",
        timeout=timeout, creationflags=CREATE_NO_WINDOW,
    )


def _say(progress: Progress, text: str) -> None:
    if progress:
        progress(text)


# --------------------------------------------------------------------------- state
def _load_state() -> dict:
    data = load_json(data_dir() / STATE_FILE, {})
    return data if isinstance(data, dict) else {}


def _save_state(data: dict) -> None:
    save_json(data_dir() / STATE_FILE, data)


def list_plans() -> list[dict]:
    result = _run(["/list"])
    plans = []
    for line in (result.stdout or "").splitlines():
        match = SCHEME_RE.search(line)
        if match:
            plans.append({"guid": match.group(1).lower(),
                          "name": match.group(2).strip(),
                          "active": line.rstrip().endswith("*")})
    return plans


def active_plan() -> dict:
    result = _run(["/getactivescheme"])
    match = SCHEME_RE.search(result.stdout or "")
    if match:
        return {"guid": match.group(1).lower(), "name": match.group(2).strip()}
    return {"guid": "", "name": "Unavailable"}


def plan_exists(guid: str) -> bool:
    """True when Windows knows *guid*, even if ``/list`` hides it.

    On Modern Standby PCs ``powercfg /list`` only shows Balanced and the active
    plan, so an inactive custom plan is checked by querying it directly.
    """
    if not guid or not GUID_RE.fullmatch(guid):
        return False
    result = _run(["/query", guid, SUB_PROCESSOR])
    return result.returncode == 0 and guid.lower() in (result.stdout or "").lower()


def find_plan(plans: list[dict] | None = None) -> str:
    """GUID of the existing 7vx plan, or ``""``."""
    plans = list_plans() if plans is None else plans
    saved = str(_load_state().get("guid", "")).lower()
    by_guid = {plan["guid"]: plan for plan in plans}
    if saved and (saved in by_guid or plan_exists(saved)):
        return saved
    for plan in plans:
        if plan["name"].strip().lower() == PLAN_NAME.lower():
            return plan["guid"]
    return ""


def read_ac_value(guid: str, setting: PlanSetting) -> int | None:
    """Current plugged-in value of *setting*; ``/qh`` also shows hidden ones."""
    result = _run(["/qh", guid, setting.subgroup, setting.setting])
    if result.returncode != 0:
        return None
    values = HEX_RE.findall(result.stdout or "")
    if len(values) < 2:
        return None
    return int(values[-2], 16)  # AC is printed just before DC


def status() -> dict:
    plans = list_plans()
    active = active_plan()
    guid = find_plan(plans)
    state = _load_state()
    previous = state.get("previous") if isinstance(state.get("previous"), dict) else {}
    return {
        "exists": bool(guid),
        "guid": guid,
        "active": bool(guid) and active.get("guid") == guid,
        "active_name": active.get("name", "Unavailable"),
        "active_guid": active.get("guid", ""),
        "base": state.get("base", ""),
        "previous_name": previous.get("name", ""),
        "plans": plans,
    }


def verify(guid: str) -> dict[str, bool | None]:
    """Map each setting key to True (tuned), False (differs) or None (unsupported)."""
    out: dict[str, bool | None] = {}
    for setting in SETTINGS:
        value = read_ac_value(guid, setting)
        out[setting.key] = None if value is None else value == setting.ac_value
    return out


# --------------------------------------------------------------------------- actions
def _duplicate_base(progress: Progress) -> tuple[str, str]:
    for base, name in BASES:
        result = _run(["/duplicatescheme", base])
        match = GUID_RE.search(result.stdout or "")
        if result.returncode == 0 and match:
            _say(progress, "Created a copy of the %s plan." % name)
            return match.group(1).lower(), name
    raise PowerPlanError(
        "Windows would not copy a built-in power plan: %s"
        % ((result.stderr or result.stdout or "").strip()[:200] or "unknown error")
    )


def _tune(guid: str, progress: Progress) -> tuple[int, list[str]]:
    applied, skipped = 0, []
    for setting in SETTINGS:
        result = _run(["/setacvalueindex", guid, setting.subgroup,
                       setting.setting, str(setting.ac_value)])
        if result.returncode == 0:
            applied += 1
            _say(progress, "%s: %s" % (setting.label, setting.shown))
        else:
            skipped.append(setting.label)
    return applied, skipped


def create_or_update(progress: Progress = None) -> str:
    """Create the 7vx plan (or re-tune it) and return its GUID."""
    state = _load_state()
    guid = find_plan()
    if guid:
        _say(progress, "Updating the existing %s plan..." % PLAN_NAME)
    else:
        _say(progress, "Creating the %s plan..." % PLAN_NAME)
        guid, base = _duplicate_base(progress)
        state["base"] = base
        renamed = _run(["/changename", guid, PLAN_NAME, PLAN_DESCRIPTION])
        if renamed.returncode != 0:
            _run(["/delete", guid])
            raise PowerPlanError("Windows would not name the new power plan.")
    state["guid"] = guid
    _save_state(state)
    applied, skipped = _tune(guid, progress)
    if not applied:
        raise PowerPlanError("Windows accepted none of the plan settings.")
    if skipped:
        _say(progress, "Not available on this PC (skipped): %s" % ", ".join(skipped))
    return guid


def activate(guid: str, progress: Progress = None) -> str:
    current = active_plan()
    state = _load_state()
    if current.get("guid") and current["guid"] != guid:
        state["previous"] = current
        _save_state(state)
    result = _run(["/setactive", guid])
    if result.returncode != 0 or active_plan().get("guid") != guid:
        raise PowerPlanError(
            "Windows did not switch to the %s plan: %s"
            % (PLAN_NAME, (result.stderr or result.stdout or "").strip()[:200])
        )
    _say(progress, "%s is now the active power plan." % PLAN_NAME)
    return guid


def build_and_activate(progress: Progress = None) -> str:
    guid = create_or_update(progress)
    activate(guid, progress)
    checks = verify(guid)
    tuned = sum(1 for value in checks.values() if value)
    supported = sum(1 for value in checks.values() if value is not None)
    return "%s is active: %d of %d settings verified." % (PLAN_NAME, tuned, supported)


def restore_previous(progress: Progress = None) -> str:
    """Switch back to the plan that was active before the 7vx plan."""
    state = _load_state()
    previous = state.get("previous") if isinstance(state.get("previous"), dict) else {}
    own = find_plan()
    # Some tools create plans that ``powercfg /list`` hides while they are not
    # active, so try the remembered plan directly before falling back.
    candidates = []
    if previous.get("guid") and str(previous["guid"]).lower() != own:
        candidates.append((str(previous["guid"]).lower(),
                           str(previous.get("name") or "the previous plan")))
    candidates.append((BALANCED, "Balanced"))
    candidates.extend((plan["guid"], plan["name"]) for plan in list_plans()
                      if plan["guid"] != own)
    for guid, name in candidates:
        result = _run(["/setactive", guid])
        if result.returncode == 0 and active_plan().get("guid") == guid:
            _say(progress, "Switched to %s." % name)
            return "Active power plan: %s" % name
    raise PowerPlanError("No other power plan is available to switch to.")


def remove_plan(progress: Progress = None) -> str:
    """Delete the 7vx plan, switching away from it first when it is active."""
    guid = find_plan()
    if not guid:
        return "The %s plan does not exist." % PLAN_NAME
    if active_plan().get("guid") == guid:
        restore_previous(progress)
    result = _run(["/delete", guid])
    if result.returncode != 0:
        raise PowerPlanError("Windows would not delete the %s plan: %s" % (
            PLAN_NAME, (result.stderr or result.stdout or "").strip()[:200]))
    state = _load_state()
    state.pop("guid", None)
    state.pop("base", None)
    _save_state(state)
    return "Deleted the %s plan." % PLAN_NAME
