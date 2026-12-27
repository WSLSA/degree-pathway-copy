#!/usr/bin/env python3
"""Bundle src/ + the data into one self-contained HTML file.

Usage:
    python3 scripts/build_app.py            # writes dist/wslsa-pathway-explorer.html

The full JSON data store keeps every workbook field. The app payload drops only fields that are
duplicated elsewhere in the store (degree-sheet copies of Pathway Data, key facts repeated from
Overview, per-row degree/major keys) and packs pathway and catalogue rows as arrays to keep the
single file small enough to email or host anywhere.

The pathways are built in the order data/recommended-2027.json gives them (see recommended.py).
"""
import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -P leaves this folder out of its imports
import recommended

ROOT = Path(__file__).resolve().parent.parent
PREREQS = ROOT / "data" / "prerequisites.json"
PRACTICE = ROOT / "data" / "practice-areas.json"
PRE2027 = ROOT / "data" / "pre2027.json"
SRC = ROOT / "src"
OUT = ROOT / "dist" / "wslsa-pathway-explorer.html"

DEGREE_FIELDS = [
    "code", "title", "label", "cp", "ftYears", "ptYears", "intake", "intakeList", "campuses", "campusList",
    "students", "majorChoices", "pathwayGroups", "assumedKnowledge", "accreditation", "exitAwards",
    "tbcSubjects", "cricos", "handbook", "fixedStructure", "sheet", "sheetIntro", "structure",
    "structureTotal", "catalogueNote", "advisorNotes", "options", "qrSvg",
]
OPTION_FIELDS = ["degree", "degreeLabel", "majorLabel", "majorCode", "majorName", "majorKind", "pathwayKey",
                 "pathwayGroup", "groupLetter", "groupUsedFor"]


# The guides workbook introduces each pathway as a plan prepared by WSLSA. On the site the plan is the student's own, and
# the pathway is where it starts, so the build says so. Fails if the workbook's wording changes, so it is looked at again.
WORDING = [
    (" data, as used in the WSLSA 2027 Degree Guide.", " data."),
    ("The recommended pathway is a WSLSA-prepared plan, not an official WSU sequence:",
     "The pathway is a starting point for you to customise, not an official WSU sequence:"),
    ("Pathways are WSLSA-prepared from the 2027 Student Handbook, not official WSU sequences.",
     "Pathways are starting points for you to customise, built from the 2027 Student Handbook, not official WSU sequences."),
]


def reworded(text):
    for old, new in WORDING:
        text = text.replace(old, new)
    if "WSLSA-prepared" in text or "Degree Guide" in text:
        raise SystemExit("The workbook describes a pathway in new words, so WORDING in build_app.py needs a look: " + text)
    return text


def payload(d):
    degrees = []
    rhythms = list(dict.fromkeys(o["rhythm"] for o in d["options"]))
    for deg in d["degrees"]:
        out = {k: deg[k] for k in DEGREE_FIELDS}
        out["sheetIntro"] = reworded(out["sheetIntro"])
        if deg.get("majorNote"):
            out["majorNote"] = deg["majorNote"]
        out["accreditation"] = [{k: a[k] for k in ("name", "abbr", "status")} for a in deg["accreditation"]]
        out["exitAwards"] = [{k: e[k] for k in ("code", "name", "exitOnly")} for e in deg["exitAwards"]]
        out["catalogue"] = [[c["component"], c["level"], c["code"], c["title"], c["autumn"], c["spring"], c["cp"],
                             c["source"]] for c in deg["catalogue"]]
        degrees.append(out)
    pathways = {}
    for key, slots in d["pathways"].items():
        pathways[key] = [[s["year"], s["session"][0], s["slot"], s["code"], s["title"], s["type"], s["offered"],
                          s["cp"], s["notes"], s["kind"], s.get("pool"),
                          [[o["code"], o["title"], o["tbcFlag"]] for o in s["options"]] if s.get("options") else None,
                          s["home"], s.get("suggest")]
                         for s in slots]
    meta = {k: d["meta"][k] for k in ("explorerIntro", "legend", "campuses", "extractedOn", "counts")}
    meta["explorerIntro"] = reworded(meta["explorerIntro"])
    meta["subjectList"] = d["meta"].get("subjectList")
    return {
        "meta": meta,
        "degrees": degrees,
        "options": [dict({k: o[k] for k in OPTION_FIELDS}, rhythm=rhythms.index(o["rhythm"])) for o in d["options"]],
        "rhythms": rhythms,
        "pathways": pathways,
        "extra": [[x["code"], x["title"]] for x in d.get("additionalSubjects", [])],
        "older": recommended.older_subjects(),
        "prereqs": prereqs(),
        "practice": {k: v for k, v in json.loads(PRACTICE.read_text(encoding="utf-8")).items() if k != "about"},
        "pre2027": pre2027(),
    }


def prereqs():
    """The Handbook's rules for the Law subjects (data/prerequisites.json), without what only a reader of the file needs."""
    src = json.loads(PREREQS.read_text(encoding="utf-8"))
    out = {k: src[k] for k in ("source", "equivalent", "unmatched")}
    out["subjects"] = {code: {k: v for k, v in e.items() if k not in ("title", "old")} for code, e in src["subjects"].items()}
    return out


def pre2027():
    """The University's pre-2027 recommended sequences (data/pre2027.json), one compact list of rows per sequence:
    [year, session letter, code or "", title or the wording of a choice, credit points, options or None]."""
    src = json.loads(PRE2027.read_text(encoding="utf-8"))
    programs = []
    for p in src["programs"]:
        seqs = []
        for s in p["sequences"]:
            rows = [[r["y"], r["s"][0], r.get("code", ""), r.get("title", r.get("text", "")), r["cp"], r.get("options")]
                    for r in s["rows"]]
            seqs.append({"name": s["name"].strip(), "cp": s["cp"], "total": s.get("total", 0),
                         "ok": bool(s.get("checked")) and s["cp"] == s.get("total", 0), "rows": rows})
        programs.append({"program": p["program"], "title": p["title"], "sequences": seqs})
    return {"source": src["source"], "programs": programs}


def data_uri(name):
    """Logo assets (made by make_logo_assets.py) are inlined so the page stays one self-contained file."""
    return "data:image/png;base64," + base64.b64encode((SRC / "assets" / name).read_bytes()).decode("ascii")


def main():
    d = recommended.arrange(recommended.load())
    data_js = json.dumps(payload(d), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = (SRC / "index.html").read_text(encoding="utf-8")
    parts = {
        "/*@@STYLES@@*/": (SRC / "styles.css").read_text(encoding="utf-8"),
        "/*@@PRINT_STYLES@@*/": (SRC / "print.css").read_text(encoding="utf-8"),
        "/*@@APP@@*/": (SRC / "app.js").read_text(encoding="utf-8"),
        "@@DATA@@": data_js,
        "@@CREST@@": data_uri("wslsa-crest.png"),
        "@@FAVICON@@": data_uri("favicon.png"),
        "@@TOUCH_ICON@@": data_uri("apple-touch-icon.png"),
    }
    for marker, content in parts.items():
        if html.count(marker) != 1:
            sys.exit(f"Template marker {marker} must appear exactly once in src/index.html")
        html = html.replace(marker, content)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB, data payload {len(data_js) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
