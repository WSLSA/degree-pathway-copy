#!/usr/bin/env python3
"""Read a prerequisite map of the Law subjects (an Excel file made from the 2027 Handbook's subject pages) into
data/prerequisites.json, which is what the Chain view, Re-Pace, Defer and Auto-fill go by.

The file has a "Core subjects" and a "Law alternates" sheet, one subject per row, and an "Old handbook subjects" sheet
for the pre-2027 subjects that 2027 pages still name. It is not kept in this repository, so run this with its path:

    python -P scripts/extract_prereqs.py "path/to/Prerequisites 2027.xlsx"

Needs openpyxl (pip install openpyxl).
"""
import json
import re
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "prerequisites.json"
HEAD_ROW = 5
# prerequisites a student may take in the same session once the University has approved a Rule Waiver, which the map does
# not hold: each was confirmed by WSLSA
WAIVER = {"LAWS 3081": ["LAWS 2008"]}
TOKEN = re.compile(r"[A-Z]{4} \d{4}|\bAND\b|\bOR\b|\(|\)")


def spaced(text):
    """LAWS1003 with its marks for old subjects becomes LAWS 1003, as codes are written everywhere else."""
    text = re.sub(r"[^\x20-\x7e]", "", str(text or ""))
    return re.sub(r"\s+", " ", re.sub(r"\b([A-Z]{4})(\d{4})\b", r"\1 \2", text)).strip()


def groups_of(text):
    """Turns "A AND (B OR C)" into [[A], [B, C]]: every group must be met, and any one subject in a group meets it."""
    tokens = TOKEN.findall(text)
    if re.sub(r"\s", "", "".join(tokens)) != re.sub(r"\s", "", text):
        sys.exit(f"Cannot read this requirement: {text}")
    pos = 0

    def either():
        nonlocal pos
        value = both()
        while pos < len(tokens) and tokens[pos] == "OR":
            pos += 1
            other = both()
            value = [a + [c for c in b if c not in a] for a in value for b in other]
        return value

    def both():
        nonlocal pos
        value = one()
        while pos < len(tokens) and tokens[pos] == "AND":
            pos += 1
            value = value + one()
        return value

    def one():
        nonlocal pos
        token = tokens[pos]
        pos += 1
        if token != "(":
            return [[token]]
        value = either()
        if tokens[pos] != ")":
            sys.exit(f"Unmatched bracket: {text}")
        pos += 1
        return value

    value = either()
    if pos != len(tokens):
        sys.exit(f"Cannot read this requirement: {text}")
    out = []
    for g in value:
        # a group is already met whenever a smaller group inside it is
        if not any(set(o) < set(g) for o in value) and not any(set(o) == set(g) for o in out):
            out.append(g)
    return out


def requisites(code, text):
    """An old subject's requisites, such as "Completed first: LAWS2004. Same session: LAWS1003", as (key, wording)."""
    for part in spaced(text).split(". "):
        label, _, rest = part.partition(": ")
        key = {"Completed first": "before", "Same session": "with", "Equivalent": "", "Incompatible": ""}.get(label)
        if key is None:
            sys.exit(f"Cannot read the requisites of {code}: {part}")
        if key:
            yield key, rest.replace(" and ", " AND ").replace(" or ", " OR ").rstrip(".")


def requirement(entry, key, text):
    text = spaced(text)
    if not text or text == "None listed":
        return
    entry[key] = groups_of(text)
    entry[key + "Text"] = text.replace(" AND ", " and ").replace(" OR ", " or ")


def table(ws):
    head = [str(c.value or "").strip() for c in ws[HEAD_ROW]]
    for row in ws.iter_rows(min_row=HEAD_ROW + 1, values_only=True):
        r = dict(zip(head, row))
        if r.get("Code"):
            yield r


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    wb = openpyxl.load_workbook(sys.argv[1], data_only=True, read_only=False)
    subjects, equivalent, unmatched = {}, {}, []
    for name in ("Core subjects", "Law alternates"):
        for r in table(wb[name]):
            code = spaced(r["Code"])
            entry = {"title": str(r["Subject"]).strip()}
            requirement(entry, "before", r["Prerequisites (completed first)"])
            requirement(entry, "with", r["Corequisites (before or same session)"])
            rule = spaced(r["Credit point or enrolment rule"])
            if rule:
                entry["rule"] = rule
                m = re.match(r"(\d+) credit points (of Law subjects)?", rule)
                if m:
                    entry["cp"] = int(m.group(1))
                    if m.group(2):
                        entry["law"] = True
            subjects[code] = entry
            m = re.search(r"Equivalent: ([A-Z]{4} \d{4})", spaced(r["Equivalent or incompatible"]))
            if m:
                equivalent[m.group(1)] = code
    for r in table(wb["Old handbook subjects"]):
        code = spaced(r["Code"])
        entry = {"title": spaced(r["Subject"]), "old": True}
        for key, text in requisites(code, r["2027 subject page requisites"]):
            requirement(entry, key, text)
        # what the 2027 page asks for that the 2024-25 Handbook did not, as those students may go by either
        was = {c for _, text in requisites(code, r["2024-25 handbook requisites (old)"]) for g in groups_of(text) for c in g}
        added = [g for key in ("before", "with") for g in entry.get(key, []) if not was & set(g)]
        if added:
            entry["added"] = added
        subjects[code] = entry
        if str(r["Closest 2848 subject"]).startswith("No counterpart"):
            unmatched.append(code)
    for code, names in WAIVER.items():
        subjects[code]["waiver"] = names
    read = re.search(r"read (\d+ \w+ \d{4})", str(wb["Core subjects"]["B2"].value))
    data = {
        "about": "Prerequisites of the Law subjects, written by scripts/extract_prereqs.py from a map of the 2027 Handbook's subject pages, so change the map and run it again. 'before' must be completed first and 'with' can be taken in the same session. Each is a list of groups: every group must be met, and any one subject in a group meets it. 'added' marks what the 2027 page of an old subject asks for and the 2024-25 Handbook did not. 'waiver' names the prerequisites that can be taken in the same session with an approved Rule Waiver. 'equivalent' holds the pairs the Handbook itself calls equivalent, and 'unmatched' the old subjects that nothing in 2027 replaces.",
        "source": "2027 Handbook",
        "read": read.group(1) if read else "",
        "equivalent": equivalent,
        "unmatched": unmatched,
        "subjects": dict(sorted(subjects.items())),
    }
    text = json.dumps(data, ensure_ascii=False, indent=1)
    # groups read better on one line each
    text = re.sub(r"\[\s+((?:\"[A-Z]{4} \d{4}\",?\s*)+)\]", lambda m: "[" + re.sub(r"\s*\n\s*", " ", m.group(1)).strip() + "]", text)
    OUT.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"{len(subjects)} subjects, {len(equivalent)} equivalent pairs, read {data['read']}")


if __name__ == "__main__":
    main()
