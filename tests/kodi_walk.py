"""A built window that is walked through with the remote and the pointer, as Kodi 21 does it."""
import re
import xml.etree.ElementTree as ET
from copy import deepcopy
from functools import lru_cache

from builder.assemble import without_expressions
from builder.check import FOCUSABLE
from test_kodi_skin_next_episode import window
from test_listening_bar_skin import FACT

HOME = r"Window\(home\)\.Property\(([\w.]+)\)"
ALONG = {"vertical": {"onup": -1, "ondown": 1}, "horizontal": {"onleft": -1, "onright": 1}}  # the ways that a list gives its children in place of their own


@lru_cache(maxsize=None)
def asked(condition):
    """(the facts of a condition, the condition as Python, which looks at each fact by itself and stops where Kodi does)"""
    facts, text = [], without_expressions(condition or "true")
    text = FACT.sub(lambda fact: f"<{facts.append(fact[0]) or len(facts) - 1}>", text)
    for sign, word in (("[", "("), ("]", ")"), ("!", " not "), ("+", " and "), ("|", " or ")):
        text = text.replace(sign, word)
    return facts, compile(re.sub(r"<(\d+)>", lambda found: f"fact({facts[int(found[1])]!r})", text).strip(), condition or "true", "eval")


def decided(condition, fact):
    """Whether a condition holds. fact: a function that says so for each thing it asks."""
    return eval(asked(condition)[1], {"fact": fact})  # noqa: S307 - conditions of our own skin


@lru_cache(maxsize=None)
def drawn(built, file):
    return window(built, file)


@lru_cache(maxsize=None)
def variables(built):
    return {node.get("name"): node for file in (built / "xml").glob("Includes_LexMedia_*.xml") for node in ET.parse(file).getroot().findall("variable")}


class Walk:
    """facts: what holds beside the properties of Home, the settings of the skin and the focus. done: what the helper or Kodi is asked for.
    chosen: the category of a page of Kodi's settings that had the focus last. Kodi marks it as focused in every picture while the focus is elsewhere."""

    def __init__(self, built, file, properties=(), facts=(), rows=()):
        self.properties, self.facts, self.done, self.at = dict(properties), {"true", *facts}, [], ""
        self.last, self.chosen = {}, ""
        self.refused = []  # controls that were asked to take the focus and cannot: Kodi takes it from the one before first, and then nothing has it
        self.variables = variables(built)
        self.root = self.read(built, file, rows)
        for group, children in dict(rows).items():
            self.root.find(f".//control[@id='{group}']").extend(children)
        self.numbered = {}
        for one in self.root.iter("control"):
            self.numbered.setdefault(one.get("id"), []).append(one)
        self.parents = {child: parent for parent in self.root.iter() for child in parent}

    def read(self, built, file, rows):
        return deepcopy(drawn(built, file)) if rows else drawn(built, file)

    def variable(self, name):
        """What a variable of the skin says now, as it is written there; one that names another variable says what that one says."""
        text = next((value.text or "" for value in self.variables[name].findall("value") if self.holds(value.get("condition"))), "")
        return re.sub(r"\$VAR\[(\w+)\]", lambda found: self.variable(found[1]), text)

    def one(self, number):
        """The control with this id; of several the one that can have the focus, else the one that is shown or at least belongs to what is shown."""
        found = self.numbered.get(str(number), [None])
        if len(found) == 1:
            return found[0]
        return next((one for looks in (self.can_focus, self.shown, lambda one: self.shown(self.parents[one])) for one in found if looks(one)), found[0])

    def next_one(self, number):
        """Where a way leads: to the control with this id that can have the focus. Without one Kodi goes on from the first of them, whether or not its header shows."""
        found = self.numbered.get(str(number), [None])
        return next((one for one in found if one is not None and self.can_focus(one)), found[0])

    def value(self, text):
        """The text with what Kodi fills in."""
        text = re.sub(r"\$VAR\[(\w+)\]", lambda found: self.variable(found[1]), text)
        text = re.sub(rf"\$(?:ESC)?INFO\[{HOME}\]", lambda found: self.properties.get(found[1], ""), text)
        text = re.sub(r"\$(?:ESC)?INFO\[(Skin\.String\(\w+\))(?:,([^\],]*))?(?:,([^\],]*))?\]", self.skin_string, text)
        return text.replace("$INFO[System.CurrentControlID]", self.at)

    def skin_string(self, found):
        """With what stands before and after it, which Kodi leaves out without a text."""
        said = self.properties.get(found[1], "")
        return f"{found[2] or ''}{said}{found[3] or ''}" if said else ""

    def label(self, name):
        """What a property of Home or a string of the skin says, None for anything else."""
        if found := re.fullmatch(HOME, name):
            return self.properties.get(found[1], "")
        return self.properties.get(name, "") if re.fullmatch(r"Skin\.String\(\w+\)", name) else None

    def fact(self, fact):
        if (found := re.fullmatch(r"String\.IsEmpty\((.*)\)", fact)) and (said := self.label(found[1])) is not None:
            return not said
        if (found := re.fullmatch(rf"String\.(IsEqual|Contains|StartsWith)\(({HOME}|Skin\.String\(\w+\)),(.*)\)", fact)):
            one, other = self.label(found[2]), self.label(found[4])
            other = found[4] if other is None else other
            return fact in self.facts or (one == other if found[1] == "IsEqual" else other in one if found[1] == "Contains" else one.startswith(other))
        if found := re.fullmatch(r"Control\.HasFocus\((-?\d+)\)", fact):
            return self.at == found[1] and int(found[1]) > 0  # Kodi cuts the upper bits off the number, so a negative one never fits
        if found := re.fullmatch(r"String\.IsEqual\(System\.CurrentControlID,(-?\d+)\)", fact):
            return self.at == found[1]
        if fact == "String.IsEmpty(System.CurrentControlID)":
            return not self.at
        if found := re.fullmatch(r"ControlGroup\((\d+)\)\.HasFocus\((-?\d+)\)", fact):
            return self.last.get(found[1]) == found[2]
        if found := re.fullmatch(r"ControlGroup\((\d+)\)\.HasFocus", fact):
            return fact in self.facts or found[1] in self.groups(self.at) or found[1] in self.groups(self.chosen)
        if found := re.fullmatch(r"Control\.IsVisible\((\d+)\)", fact):
            return self.one(found[1]) is not None and self.shown(self.one(found[1]))
        return fact in self.facts

    def holds(self, condition):
        return decided(condition, self.fact)

    def above(self, one):
        while (one := self.parents.get(one)) is not None:
            yield one

    def groups(self, number):
        return [group.get("id") for group in self.above(self.one(number)) if group.get("id")] if number else []

    def shown(self, one):
        return all(self.holds(node.findtext("visible")) for node in (one, *self.above(one)) if node.tag == "control")

    def can_focus(self, one):
        return self.takes_focus(one) and self.shown(one)

    def takes_focus(self, one):
        """Whether a control takes the focus that is given to its number, and keeps it. Kodi asks only the control itself, not the groups around it. It looks at the
        conditions of a control as it draws the group around, so one in a hidden group is still what it was before: here it counts as shown and enabled."""
        if one is None or one.get("type") not in (*FOCUSABLE, "togglebutton", "scrollbar", "edit"):
            return False
        around = next((group for group in self.above(one) if group.tag == "control"), None)
        return around is not None and not self.shown(around) or self.holds(one.findtext("visible")) and self.holds(one.findtext("enable"))

    def look(self):
        """What Kodi does after every picture: the focus of a control that cannot have it any more goes to the default control of the window, or to nothing."""
        if self.at and not self.takes_focus(self.one(self.at)):
            self.at = ""
            self.focus(self.root.findtext("defaultcontrol"))
        return self

    def siblings(self, one, step):
        """What a list of controls gives its children: the one before or after, or its own way at the end."""
        row = [child for child in self.parents[one] if child.tag == "control"]
        place = row.index(one) + step
        return [("true", row[place].get("id") or "")] if 0 <= place < len(row) else None

    def ways(self, one, tag):
        inside = self.parents.get(one)
        own = [(way.get("condition"), way.text) for way in one.findall(tag) if way.text]
        if inside is None or inside.get("type") != "grouplist":
            return own
        along = ALONG[inside.findtext("orientation", "vertical")]
        if tag in along:
            return self.siblings(one, along[tag]) or self.ways(inside, tag)
        return own or self.ways(inside, tag)

    def leads_to(self, one):
        """Whether a key that leads to a control gives it the focus. A group takes it for what is inside, so one with nothing for the focus is passed over."""
        return self.shown(one) and (self.can_focus(one) or one.get("type") in ("group", "grouplist") and any(self.can_focus(child) for child in one.iter("control")))

    def due(self, actions):
        return [text for when, text in actions if self.holds(when)]

    def run(self, actions):
        self.do(self.due(actions))

    def do(self, texts):
        for text in texts:
            action = self.value(text)
            name, _, inside = action.partition("(")
            inside = inside[:-1]
            if action.lstrip("-").isdigit() or action == "noop":
                continue
            if name == "SetProperty":
                key, _, value = inside.removesuffix(",home").partition(",")
                self.properties[key] = value
            elif name == "ClearProperty":
                self.properties.pop(inside.removesuffix(",home"), None)
            elif name == "SetFocus":
                self.focus(inside.partition(",")[0])  # a list gets the focus on one of its items
            elif action == "Action(Left)":
                self.key("onleft")
            elif action == "Action(Back)":
                self.key("onback")
            else:
                self.done.append(action)

    def point(self, number=None):
        """The pointer over a control, or a key that has led to it. Without a number the pointer over nothing: every group forgets the control it had last, and
        the focus goes to what lies behind the whole screen. Where nothing does, the category that Kodi marks counts as the one with the focus."""
        if number is None:
            self.last.clear()
            self.at = self.chosen  # what the pointer has left loses the focus before anything else gets it
            behind = (one.get("id") for one in self.root.iter("control") if (one.findtext("width"), one.findtext("height")) == ("1920", "1080") and self.can_focus(one))
            number = next(behind, None)
            if number is None:
                return self
        self.focus(number)
        assert self.at == str(number), f"{number} cannot have the focus"
        return self

    def focus(self, number):
        """Kodi leaves the focus where it is when a control cannot have it. What a control does as it gets the focus is decided while none has it,
        and done once it has it."""
        one = self.one(number)
        if one is None:
            return
        if one.get("type") in ("group", "grouplist") and self.shown(one):
            inside = [child for child in one.iter("control") if child is not one and self.can_focus(child)]
            default = one.find("defaultcontrol")
            wanted = [default.text] if default is not None and default.get("always") == "true" else [self.last.get(str(number)), default.text if default is not None else None]
            groups = [child for child in one.iter("control") if child is not one and child.get("type") in ("group", "grouplist") and self.shown(child) and any(other in inside for other in child.iter("control"))]
            found = next((child for name in wanted if name for child in (*inside, *groups) if child.get("id") == name), inside[0] if inside else None)
            if found is not None:
                self.focus(found.get("id"))
        elif self.takes_focus(one):
            self.at = ""  # the control before has lost it already, and this one does not have it yet
            texts = self.due(self.on_focus(one))
            self.at = str(number)
            for group in self.groups(self.at):
                self.last[group] = self.at
            if -200 <= int(number) < -180:
                self.chosen = self.at
            self.do(texts)
            if self.chosen:
                self.run(self.on_focus(self.one(self.chosen)))
        else:
            self.refused.append(str(number))

    def on_focus(self, one):
        return [(way.get("condition"), way.text) for way in one.findall("onfocus")]

    def key(self, tag):
        """A key of the remote. Back closes the window when no control has a way for it. Without a focus a key only gives it to the default control of the window."""
        if not self.at:
            self.done += ["closed"] if tag == "onback" else []
            self.focus(self.root.findtext("defaultcontrol"))
            return self
        one, seen = self.one(self.at), {self.at}
        while one is not None:
            ways = self.ways(one, tag)
            self.run(ways)
            to = next((way for when, way in ways if way.lstrip("-").isdigit() and self.holds(when)), None)
            if to is None or to in seen:
                break
            seen.add(to)
            one = self.next_one(to)
            if one is not None and self.leads_to(one):
                self.focus(to)
                return self
        if tag == "onback" and not self.ways(self.one(self.at), tag):
            self.done.append("closed")
        elif tag == "onback" and not any(self.holds(when) for when, _ in self.ways(self.one(self.at), tag)):
            self.done.append("closed")
        return self

    def click(self, number=None):
        """OK on the control with the focus, or the pointer on another one."""
        if number:
            self.point(number)
        self.run([(way.get("condition"), way.text) for way in self.one(self.at).findall("onclick")])
        return self
