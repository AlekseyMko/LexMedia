"""What the built windows promise the remote, for lab/crawl.py: every control that can take the focus and where each key leads from it."""
import xml.etree.ElementTree as ET
from pathlib import Path

from .check import FOCUSABLE, NAVIGATION

HIDDEN = {690, 9990, 9991, 9992, 9993}  # the area beside a sheet, the step back, the line that only the pointer uses, the step back from the buttons above the queue, the way from the pill of the playing screen


def filled(text, given):
    for name, value in given.items() if "$PARAM[" in text else ():
        text = text.replace(f"$PARAM[{name}]", value)
    return text.strip()


def controls(folder):
    """{window file: {id: {direction: [targets]}}}. Includes are followed whatever their conditions: a control that is not there refuses the focus."""
    trees = {file.name: ET.parse(file).getroot() for file in sorted(Path(folder).glob("*.xml"))}
    includes = {node.get("name"): node for tree in trees.values() for node in tree.iter("include") if node.get("name")}

    def collect(node, given, seen, out):
        for one in node:
            if one.tag == "control" and one.get("type") in FOCUSABLE and one.get("id"):
                number = filled(one.get("id"), given)
                if number.isdigit() and int(number) not in HIDDEN:
                    leads = out.setdefault(int(number), {})
                    for direction in NAVIGATION:
                        targets = [filled(way.text or "", given) for way in one.findall(direction)]
                        leads.setdefault(direction, []).extend(target for target in targets if target not in ("", "noop", number))
            if one.tag == "include":
                name = one.get("content") or (one.text or "").strip()
                if name in includes and name not in seen:
                    usual = {param.get("name"): param.text or "" for param in includes[name].findall("param")}
                    passed = {param.get("name"): filled(param.text or "", given) for param in one.findall("param")}
                    collect(includes[name], usual | passed, (*seen, name), out)
            collect(one, given, seen, out)
        return out
    return {name: collect(tree, {}, (), {}) for name, tree in trees.items() if tree.tag == "window"}
