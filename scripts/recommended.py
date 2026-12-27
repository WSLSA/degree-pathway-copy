#!/usr/bin/env python3
"""Lay the 2027 pathways out in the order data/recommended-2027.json gives them.

The source workbook stays exactly as it was extracted, in data/wslsa-2027.json: it says which subjects a degree
has, and data/recommended-2027.json says which session each of them is shown in. build_app.py builds the site from
what arrange() returns and validate_data.py checks the same thing, so what is checked is what is published.

    python -P scripts/recommended.py            # prints every pathway session by session
    python -P scripts/recommended.py 2848 2788  # only these degrees
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SESSION = {"A": "Autumn", "S": "Spring"}
DASH = "—"
TBC_NOTE = "Session not yet published (TBC)"


def place(row):
    """The place of a row, which is its id in the app: 2A3 is the third row of Year 2 Autumn."""
    return f"{row['year']}{row['session'][0]}{row['slot']}"


def order(session):
    return int(session[0]) * 2 + (session[1] == "S")


def is_law(row):
    return row["kind"] == "llb" or (row["kind"] == "fixed" and row["type"] == "Law")


def is_core(row):
    return row["kind"] == "fixed" and row["type"] in ("Law", "Non-law")


def offered(entry, session):
    """What the catalogue lists for a subject in a session, in the words the pathway rows use."""
    value = entry["autumn"] if session == "Autumn" else entry["spring"]
    return value + " (2026)" if entry["source"].startswith("2026") and value not in (None, DASH, "TBC") else value


def rule_for(rules, key):
    """The entry of a list that names a pathway, or its degree, or failing both every other pathway."""
    for name in (key, key.split("|")[0], "*"):
        for rule in rules:
            if name in rule["for"]:
                return rule
    return None


def arrange_rows(key, rows, catalogue, plan):
    layout = rule_for(plan["law"], key)["sessions"]
    moves = dict((rule_for(plan["moves"], key) or {"to": {}})["to"])
    core = {r["code"]: r for r in rows if r["kind"] == "fixed" and r["type"] == "Law"}
    slots = [r for r in rows if r["kind"] == "llb"]
    alternates = [(s, i) for s in layout for i, x in enumerate(layout[s]) if isinstance(x, dict)]
    if len(alternates) != len(slots):
        raise SystemExit(f"{key}: {len(slots)} LLB Alternate slots, but its layout has {len(alternates)}")
    # an LLB Alternate slot keeps its session type where it can, so that a subject already chosen for it still runs there
    filled = {}
    for same in (True, False):
        for at in alternates:
            spare = [r for r in slots if not same or r["session"][0] == at[0][1]]
            if at not in filled and spare:
                filled[at] = spare[0]
                slots.remove(spare[0])
    sessions = {}
    for s, names in layout.items():
        for i, name in enumerate(names):
            if isinstance(name, dict):
                sessions.setdefault(s, []).append(dict(filled[(s, i)], suggest=name["alternate"]))
            elif name in core:
                sessions.setdefault(s, []).append(core.pop(name))
            else:
                raise SystemExit(f"{key}: {name} is in its layout twice, or is not one of its law subjects")
    if core:
        raise SystemExit(f"{key}: its layout has no place for {', '.join(core)}")
    # After the law subjects come the ones every student of the degree takes, in the workbook's order, then those of the
    # major, with any moved into the session last, and then those of a minor. The part-time view takes the first two
    # subjects of a session a year before the others, so this order is part of what validate_data.py checks.
    others = {}
    for r in rows:
        if is_law(r):
            continue
        s = place(r)[:2]
        for name in (place(r), r["code"]):
            s = moves.pop(name, s)
        others.setdefault(s, []).append((not is_core(r), r["type"] == "Minor", not is_core(r) and s != place(r)[:2], r))
    if moves:
        raise SystemExit(f"{key}: nothing in it to move for {', '.join(moves)}")
    for s, found in others.items():
        sessions.setdefault(s, []).extend(r for *_, r in sorted(found, key=lambda x: x[:3]))
    out = []
    for s in sorted(sessions, key=order):
        for i, r in enumerate(sessions[s]):
            row = dict(r, home=place(r), year=int(s[0]), session=SESSION[s[1]], slot=i + 1)
            if r["kind"] in ("fixed", "option") and r["code"] in catalogue:
                row["offered"] = offered(catalogue[r["code"]], row["session"])
                if row["offered"] == "TBC" or row["notes"] == TBC_NOTE:
                    row["notes"] = TBC_NOTE if row["offered"] == "TBC" else None
            out.append(row)
    return out


def arrange(d):
    """The data with every pathway in its recommended order. Each row keeps its place in the workbook as `home`, and an
    LLB Alternate slot has the subject suggested for it as `suggest`."""
    plan = json.loads((DATA / "recommended-2027.json").read_text(encoding="utf-8"))
    known = plan["sessions"]["subjects"]
    degrees = []
    for deg in d["degrees"]:
        catalogue = [dict(c, **known[c["code"]]) if c["code"] in known else c for c in deg["catalogue"]]
        unpublished = {c for c in deg["tbcSubjects"] if c not in known} | {c for c, e in known.items() if "TBC" in e.values()}
        degrees.append(dict(deg, catalogue=catalogue, tbcSubjects=sorted(unpublished)))
    by_code = {}
    for deg in degrees:
        by_code[deg["code"]] = {}
        for c in deg["catalogue"]:
            by_code[deg["code"]].setdefault(c["code"], c)
    pathways = {key: arrange_rows(key, rows, by_code[key.split("|")[0]], plan) for key, rows in d["pathways"].items()}
    # majors whose core subjects sit in the same sessions share a pathway, and are lettered in the order they are listed
    options = {o["pathwayKey"]: dict(o) for o in d["options"]}
    for deg in degrees:
        groups = {}
        for key in deg["options"]:
            groups.setdefault(tuple(sorted((place(r)[:2], r["code"]) for r in pathways[key] if is_core(r))), []).append(key)
        deg["pathwayGroups"] = len(groups)
        for i, keys in enumerate(groups.values()):
            letter = chr(65 + i) if len(groups) > 1 else None
            names = [options[k]["majorName"] for k in keys] if letter else []
            for k in keys:
                options[k].update(groupLetter=letter, groupUsedFor=names, rhythm=rule_for(plan["law"], k)["rhythm"],
                                  pathwayGroup=f"Pathway {letter} (used for: {', '.join(names)})" if letter else "Single recommended pathway for this degree")
    return dict(d, degrees=degrees, options=[options[o["pathwayKey"]] for o in d["options"]], pathways=pathways)


def older_subjects():
    """The sessions of the pre-2027 law subjects, which no 2027 degree lists: {code: [autumn, spring]}."""
    older = json.loads((DATA / "recommended-2027.json").read_text(encoding="utf-8"))["sessions"]["older"]
    return {code: [e["autumn"], e["spring"]] for code, e in older.items() if code != "about"}


def load(workbook=DATA / "wslsa-2027.json"):
    """The workbook's degrees with the ones it has no sheet for (see make_arts_laws.py)."""
    d = json.loads(Path(workbook).read_text(encoding="utf-8"))
    extra = json.loads((DATA / "handbook-degrees.json").read_text(encoding="utf-8"))
    return dict(d, degrees=d["degrees"] + extra["degrees"], options=d["options"] + extra["options"],
                pathways=dict(d["pathways"], **extra["pathways"]))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    d = arrange(load())
    names = {o["pathwayKey"]: o for o in d["options"]}
    for key, rows in d["pathways"].items():
        if len(sys.argv) > 1 and key.split("|")[0] not in sys.argv[1:]:
            continue
        o = names[key]
        print(f"\n{key} {o['majorName'] or ''}" + (f" (Pathway {o['groupLetter']})" if o["groupLetter"] else ""))
        for s in dict.fromkeys(place(r)[:2] for r in rows):
            print(f"  {s}  " + ", ".join(
                (r["code"] if re.match(r"[A-Z]{4} \d", r["code"]) else r["title"].replace(" (see list)", "")) + (f" [{r['suggest']}]" if r.get("suggest") else "")
                for r in rows if place(r)[:2] == s))


if __name__ == "__main__":
    main()
