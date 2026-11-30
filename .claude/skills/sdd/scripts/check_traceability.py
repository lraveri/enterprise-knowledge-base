"""Check that the IDs used across the SDD documents are defined and linked."""

import re
import sys
from pathlib import Path

ID = re.compile(r"\b(FR|QP|OQ|AC|A|P|S|T)-(\d+)([a-z]?)\b")
RANGE = re.compile(r"\bAC-(\d+)\s*(?:\u2013|\u2026|\.\.)\s*(?:AC-)?(\d+)\b")
FILES = ("requirement", "assumptions", "system-design", "spec", "tasks")


def ids(text: str, prefix: str) -> set[str]:
    """Return the IDs with this prefix mentioned in text, expanding AC ranges."""
    found = {f"{p}-{n}{s}" for p, n, s in ID.findall(text) if p == prefix}
    if prefix == "AC":
        for start, end in RANGE.findall(text):
            found |= {f"AC-{n:0{len(start)}d}" for n in range(int(start), int(end) + 1)}
    return found


def rows(text: str) -> list[list[str]]:
    """Return the cells of every Markdown table row."""
    return [
        [cell.strip().strip("*") for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.startswith("|")
    ]


def defined(text: str, prefix: str) -> set[str]:
    """Return IDs that open a table row or a bold list item."""
    first = {row[0] for row in rows(text) if ID.fullmatch(row[0])}
    first |= set(re.findall(r"^\s*- \*\*([A-Z]+-\d+)\*\*", text, re.MULTILINE))
    return {item for item in first if item.startswith(f"{prefix}-")}


def section(text: str, title: str) -> str:
    """Return the body of the level-two section whose heading contains title."""
    parts = re.split(r"^## ", text, flags=re.MULTILINE)
    return "".join(part for part in parts if title.lower() in part.split("\n", 1)[0].lower())


def check(docs: dict[str, str]) -> list[str]:
    """Return one message per broken or missing link between the documents present."""
    problems: list[str] = []
    everything = "\n".join(docs.values())
    sources = {
        "FR": "requirement",
        "QP": "requirement",
        "OQ": "requirement",
        "A": "assumptions",
        "P": "assumptions",
        "S": "spec",
        "AC": "spec",
        "T": "tasks",
    }
    for prefix, name in sources.items():
        if name in docs:
            unknown = ids(everything, prefix) - defined(docs[name], prefix)
            problems += [
                f"{item}: referenced but not defined in {name}.md" for item in sorted(unknown)
            ]

    def require(wanted: set[str], present: set[str], message: str) -> None:
        problems.extend(f"{item}: {message}" for item in sorted(wanted - present))

    requirement = docs.get("requirement", "")
    if assumptions := docs.get("assumptions"):
        closed = ids("\n".join("|".join(row) for row in rows(assumptions)), "OQ")
        require(defined(requirement, "OQ"), closed, "no assumption closes it")
    if answer := docs.get("system-design") or docs.get("spec"):
        for prefix in ("FR", "QP"):
            mentioned = ids(answer, prefix)
            for low, high in re.findall(rf"{prefix}-(\d+)\u2026(\d+)", answer):
                mentioned |= {f"{prefix}-{n}" for n in range(int(low), int(high) + 1)}
            require(defined(requirement, prefix), mentioned, "not addressed in the design or spec")
    for row in rows(docs.get("spec", "")):
        if row[0].startswith("S-") and not any(ids("|".join(row[1:]), p) for p in ("A", "P")):
            problems.append(f"{row[0]}: cites no assumption")
    if tasks := docs.get("tasks"):
        criteria = defined(docs.get("spec", ""), "AC")
        require(criteria, ids(section(tasks, "task list"), "AC"), "no task delivers it")
        matrix = section(tasks, "matrix")
        require(criteria, defined(matrix, "AC"), "missing from the acceptance matrix")
        for row in rows(matrix):
            if row[0].startswith("AC-") and row[-1].lower() == "passed" and row[-2] in ("", "—"):
                problems.append(f"{row[0]}: passed without proof")
    return problems


def main() -> int:
    """Check the specs folder given as argument; exit 1 when something is broken."""
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "specs")
    docs = {
        name: path.read_text(encoding="utf-8")
        for name in FILES
        if (path := folder / f"{name}.md").is_file()
    }
    if "spec" not in docs and (poc := folder / "poc-spec.md").is_file():
        docs["spec"] = poc.read_text(encoding="utf-8")
    if not docs:
        sys.stdout.write(f"no spec documents found in {folder}\n")
        return 2
    problems = check(docs)
    report = "\n".join(problems) if problems else "no broken links"
    sys.stdout.write(f"checked {', '.join(docs)}\n{report}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
