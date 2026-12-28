#!/usr/bin/env python3
"""Bundle src/ + the data into one self-contained HTML file.

Usage:
    python3 scripts/build_app.py            # writes dist/wslsa-pathway-explorer.html and dist/wslsa-website-page.txt

The first is the explorer as one web page, and the second is the same page as code to paste into the WSLSA website.

The full JSON data store keeps every workbook field. The app payload drops only fields that are
duplicated elsewhere in the store (degree-sheet copies of Pathway Data, key facts repeated from
Overview, per-row degree/major keys), and it writes each subject and each pathway row once, however
many degrees share it, because a page this size is mostly waiting for the download on a phone. For the
same reason the page is built without the comments and indentation of src/, so src/ is the place to read
and change it.

The pathways are built in the order data/recommended-2027.json gives them (see recommended.py).
"""
import base64
import gzip
import itertools
import json
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -P leaves this folder out of its imports
import recommended

ROOT = Path(__file__).resolve().parent.parent
PREREQS = ROOT / "data" / "prerequisites.json"
PRACTICE = ROOT / "data" / "practice-areas.json"
PRE2027 = ROOT / "data" / "pre2027.json"
SRC = ROOT / "src"
OUT = ROOT / "dist" / "wslsa-pathway-explorer.html"
WEBSITE = ROOT / "dist" / "wslsa-website-page.txt"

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


class Table:
    """Rows that many degrees share, each written once and pointed to by its number."""
    def __init__(self):
        self.rows, self.at = [], {}

    def add(self, row):
        key = json.dumps(row)
        if key not in self.at:
            self.at[key] = len(self.rows)
            self.rows.append(row)
        return self.at[key]


def subject_list(subjects):
    """The other WSU subjects as one line of text per subject area: {"ACCT": "0002Accounting Fundamentals (WSTC)|..."}."""
    out = {}
    for area, group in itertools.groupby(subjects, key=lambda x: x["code"][:4]):
        lines = [x["code"][5:] + x["title"] for x in group]
        if area in out or any("|" in line or not re.match(r"\d{4}\S", line) for line in lines):
            sys.exit(f"The {area} subjects of the subject list cannot be packed: check their order, codes and titles")
        out[area] = "|".join(lines)
    return out


def payload(d):
    subjects, rows = Table(), Table()
    degrees = []
    rhythms = list(dict.fromkeys(o["rhythm"] for o in d["options"]))
    for deg in d["degrees"]:
        out = {k: deg[k] for k in DEGREE_FIELDS}
        out["sheetIntro"] = reworded(out["sheetIntro"])
        if deg.get("majorNote"):
            out["majorNote"] = deg["majorNote"]
        out["accreditation"] = [{k: a[k] for k in ("name", "abbr", "status")} for a in deg["accreditation"]]
        out["exitAwards"] = [{k: e[k] for k in ("code", "name", "exitOnly")} for e in deg["exitAwards"]]
        # [component, [the numbers of its subjects]] for each run of one component, in the order of the catalogue
        out["catalogue"] = [[name, [subjects.add([c["level"], c["code"], c["title"], c["autumn"], c["spring"], c["cp"], c["source"]])
                                    for c in run]]
                            for name, run in itertools.groupby(deg["catalogue"], key=lambda c: c["component"])]
        degrees.append(out)
    pathways = {}
    for key, slots in d["pathways"].items():
        # [the place it is shown in, the number of its row, and its place in the workbook where that is another one]
        pathways[key] = []
        for s in slots:
            place = f"{s['year']}{s['session'][0]}{s['slot']}"
            row = rows.add([s["code"], s["title"], s["type"], s["offered"], s["cp"], s["notes"], s["kind"], s.get("pool"),
                            [[o["code"], o["title"], o["tbcFlag"]] for o in s["options"]] if s.get("options") else None])
            pathways[key].append([place, row] + ([s["home"]] if s["home"] != place else []))
    meta = {k: d["meta"][k] for k in ("explorerIntro", "legend", "campuses", "extractedOn", "counts")}
    meta["explorerIntro"] = reworded(meta["explorerIntro"])
    meta["subjectList"] = d["meta"].get("subjectList")
    return {
        "meta": meta,
        "degrees": degrees,
        "options": [dict({k: o[k] for k in OPTION_FIELDS}, rhythm=rhythms.index(o["rhythm"])) for o in d["options"]],
        "rhythms": rhythms,
        "pathways": pathways,
        "subjects": subjects.rows,
        "rows": rows.rows,
        "extra": subject_list(d.get("additionalSubjects", [])),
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


def reversed_logo():
    """The logo for dark grounds (made by trace_logo.py), in the two forms the page takes it in: the crest as an image that the
    styles colour, and the two lines of the name as shapes that the markup points to."""
    parts = {name: (box, art) for name, box, art in re.findall(r'<svg id="([\w-]+)"[^>]*viewBox="([^"]+)">(.*?)</svg>',
                                                               (SRC / "assets" / "wslsa-logo.svg").read_text(encoding="utf-8"))}
    box, art = parts.pop("crest")
    crest = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">{art}</svg>'.replace('"', "'")
    name = "".join(f'<symbol id="logo-{k}" viewBox="{v[0]}">{v[1]}</symbol>' for k, v in parts.items())
    return "data:image/svg+xml," + urllib.parse.quote(crest, safe=" '/:=,-"), name


def tight(text):
    """Lines without the space around them, and no empty ones."""
    return "\n".join(line.strip() for line in text.split("\n") if line.strip())


def tight_css(name):
    return tight(re.sub(r"/\*.*?\*/", "", (SRC / name).read_text(encoding="utf-8"), flags=re.S))


def tight_js(name):
    """The app without its comments and indentation. A line is only a comment, or only indented, when no string runs over
    it, so this stops if one ever does (a template string, or a line that ends in a backslash)."""
    text = (SRC / name).read_text(encoding="utf-8")
    if "`" in text or re.search(r"\\\n", text):
        sys.exit(f"src/{name} has a string that runs over a line, so its comments cannot be left out line by line")
    text = re.sub(r"^\s*/\*.*?\*/\s*$", "", text, flags=re.S | re.M)
    return "// built from src/ by scripts/build_app.py\n" + tight(re.sub(r"^\s*//.*$", "", text, flags=re.M))


def website_page(html):
    """The explorer as code for its page on the WSLSA website. The Source editor there tidies the markup of a page that is pasted into
    it (it leaves out every empty element, for one) and keeps a script as it is, so the explorer travels packed inside a script. The
    notes of the template are left out, so the file holds the code to paste and nothing else."""
    template = (SRC / "website-page.html").read_text(encoding="utf-8")
    before, after = tight(re.sub(r"<!--.*?-->|/\*.*?\*/|^\s*//.*?$", "", template, flags=re.S | re.M)).split("@@PACKED@@")
    page = html.encode("utf-8")
    try:
        old = WEBSITE.read_text(encoding="utf-8")
        if old.startswith(before) and old.endswith(after) and gzip.decompress(base64.b64decode(old[len(before):-len(after)])) == page:
            return old  # another version of zlib packs the same page into other text, which is no change
    except (OSError, ValueError, EOFError):
        pass  # there is none yet, or it was cut short
    text = base64.b64encode(gzip.compress(page, 9, mtime=0)).decode("ascii")
    return before + "\n".join(re.findall(".{1,150}", text)) + after


def main():
    d = recommended.arrange(recommended.load())
    data_js = json.dumps(payload(d), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = re.sub(r"<!--.*?-->|^\s*//.*?$", "", (SRC / "index.html").read_text(encoding="utf-8"), flags=re.S | re.M)
    html = tight(html) + "\n"
    crest_reversed, name = reversed_logo()
    parts = {
        "/*@@STYLES@@*/": tight_css("styles.css"),
        "/*@@PRINT_STYLES@@*/": tight_css("print.css"),
        "/*@@APP@@*/": tight_js("app.js"),
        "@@DATA@@": data_js,
        "@@CREST_SMALL@@": data_uri("wslsa-crest-small.png"),
        "@@CREST@@": data_uri("wslsa-crest.png"),
        "@@CREST_REVERSED@@": crest_reversed,
        "@@NAME@@": name,
        "@@FAVICON@@": data_uri("favicon.png"),
    }
    for marker, content in parts.items():
        if html.count(marker) != 1:
            sys.exit(f"Template marker {marker} must appear exactly once in src/index.html")
        html = html.replace(marker, content)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB, data payload {len(data_js) / 1024:.0f} KB)")
    WEBSITE.write_text(website_page(html), encoding="utf-8")
    print(f"Wrote {WEBSITE} ({WEBSITE.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
