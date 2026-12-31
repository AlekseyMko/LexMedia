"""Every property of the Home window that the helper or the skin writes, read from their sources without running them. A write whose name cannot be read
fails, so that none goes unseen."""
import ast
import re

GIVEN = {("kodi", "write_rows"), ("kodi", "show_sheet"), ("kodi", "run"), ("area_home", "show_row"), ("area_home", "bake"), ("area_home", "appeared"), ("area_library", "put"), ("area_library", "put_rows"),
         ("area_library", "clear_page"), ("area_library", "write_page"),("area_edit", "put"), ("prompt", "put"), ("next_episode", "put"), ("clock_menu", "tell"), ("area_music", "tell"),
         ("odd_names", "setProperty")}  # they write the names they are given, and `run` a mark that goes at once; those who call them are looked at
PUTS = {"area_library": "", "own_libraries": "","area_edit": "ed.", "prompt": "prompt", "next_episode": "next."}  # what the `put` of a module writes before the name
OTHER_PUTS = {"area_music", "parent_items"}  # songs into the queue, a setting of Kodi
TELLS = {"area_music": "", "clock_menu": "clock."}
ROWS_AT = {"write_rows": 0, "write_page": 0, "put_rows": 0, "show_row": 0, "show_sheet": 1}
OF_ESTUARY = {"PlayerInfoDialogFocus", "TextViewer_Header", "TextViewer_Text", "fanart", "infobackground", "listposition", "settingslist_content", "settingslist_header"}


def texts(node, constants):
    """What an expression can say, with * for what changes; nothing when it cannot be read."""
    if isinstance(node, ast.Constant):
        return {node.value} if isinstance(node.value, str) else set()
    if isinstance(node, ast.JoinedStr):
        said = {""}
        for part in node.values:
            inside = texts(part.value if isinstance(part, ast.FormattedValue) else part, constants) or {"*"}
            said = {before + one for before in said for one in inside}
        return said
    if isinstance(node, ast.IfExp):
        both = [texts(side, constants) for side in (node.body, node.orelse)]
        return both[0] | both[1] if all(both) else set()
    known = constants.get(node.id) if isinstance(node, ast.Name) else None
    return known if isinstance(known, set) else set()


def enclosed(node, known, function=""):
    """Every node with the name of the function it stands in and the texts that are known there: the constants, and the variable of a loop over
    names that stand in the source."""
    for child in ast.iter_child_nodes(node):
        yield child, function, known
        if isinstance(child, ast.FunctionDef):
            own = {**known, **{one.arg: set() for one in child.args.args}}
            own.update({one.targets[0].id: one.value for one in ast.walk(child) if isinstance(one, ast.Assign) and isinstance(one.targets[0], ast.Name) and isinstance(one.value, ast.Dict)})
            yield from enclosed(child, own, child.name)
        elif isinstance(child, ast.For):
            over, target = child.iter, child.target.elts[0] if isinstance(child.target, ast.Tuple) else child.target
            if isinstance(over, ast.Call) and called(over)[0] == "items":
                over = known.get(getattr(called(over)[1], "id", ""))
            names = over.keys if isinstance(over, ast.Dict) else over.elts if isinstance(over, (ast.Tuple, ast.List)) and not isinstance(child.target, ast.Tuple) else []
            found = [texts(name, known) for name in names]
            yield from enclosed(child, {**known, getattr(target, "id", ""): set().union(*found) if all(found) else set()}, function)
        else:
            yield from enclosed(child, known, function)


def called(node):
    """(what is called, on whom)"""
    if isinstance(node.func, ast.Attribute):
        return node.func.attr, node.func.value
    return getattr(node.func, "id", ""), None


def on_an_item(owner):
    """An entry of a list, or a window of the helper's own."""
    return isinstance(owner, ast.Subscript) or getattr(owner, "id", "") in ("item", "self") or isinstance(owner, ast.Call) and getattr(owner.func, "id", "") == "super"


def written_by(module, source):
    """(names, names of lists of rows) of a module of the helper, without the lm. in front."""
    tree, names, rows = ast.parse(source), set(), set()
    constants = {node.targets[0].id: texts(node.value, {}) for node in tree.body
                 if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant)}
    nodes = list(enclosed(tree, constants))
    handed = {node.name for node, *_ in nodes if isinstance(node, ast.FunctionDef) and {"put", "write"} & {one.arg for one in node.args.args}}  # they call it themselves
    passed = {id(part) for node, *_ in nodes if isinstance(node, ast.JoinedStr) for part in node.values}
    passed |= {id(one) for node, *_ in nodes if isinstance(node, ast.Call) and called(node)[0] in ("getProperty", "clearProperty") for one in node.args}

    def read(found, line, function, prefix=None):
        said = {text[3:] if text.startswith("lm.") else prefix + text for text in found if prefix is not None or text.startswith("lm.")}
        if (module, function) in GIVEN:
            return {text for text in said if "*" not in text}
        assert said and len(said) == len(found) and not any(text.startswith("*") for text in said), f"{module}.{function}, line {line}: which name is written?"
        return said

    for node, function, known in nodes:
        if isinstance(node, (ast.Constant, ast.JoinedStr)) and id(node) not in passed:
            for text in texts(node, known):
                if re.fullmatch(r"lm\.[^*\s]\S*", text):
                    names |= read({text}, node.lineno, function)
                for name in re.findall(r"SetProperty\(((?:lm\.|\*)[^,)]*)", text):
                    names |= read({name}, node.lineno, function)
        if not isinstance(node, ast.Call):
            continue
        what, owner = called(node)
        whose = module if owner is None or getattr(owner, "id", "") == "kodi" else getattr(owner, "id", "")
        written = []
        if what == "setProperty" and not on_an_item(owner):
            written.append((node.args[0], None))
        if what in ROWS_AT:
            rows |= read(texts(node.args[ROWS_AT[what]], known), node.lineno, function, "")
        if what == "write_page":
            names |= {f"{name}.count" for name in texts(node.args[0], known)}
        if what == "show_row":
            written.append((node.args[0], ""))
        if what == "put" and (owner is None and module not in OTHER_PUTS or whose in PUTS) or what == "write" and owner is None and module == "area_library":
            written.append((node.args[0], PUTS.get(whose)))
        if what not in handed:
            written += [(after, PUTS.get(whose)) for one, after in zip(node.args, node.args[1:]) if getattr(one, "id", getattr(one, "attr", "")) == "put"]
        for name, prefix in written:
            names |= read(texts(name, known), node.lineno, function, prefix)
        if what == "tell" and whose in TELLS:
            for one in node.keywords:
                given = one.value.keys if isinstance(one.value, ast.Dict) else [getattr(one.value, "key", one.value)]  # the key of a comprehension
                keys = [{one.arg}] if one.arg else [texts(key, known) for key in given]
                names |= {name.replace("_", ".") for key in keys for name in read(key, node.lineno, function, TELLS[whose])}
    return names, rows


def written_in(text):
    """The names an XML file of the skin writes, without the lm. in front."""
    found = set()
    for name in re.findall(r"SetProperty\(((?:\$\w+\[[^\]]*\]|[^,$<])+),[^<]*,\s*[hH]ome\)", text):
        if name not in OF_ESTUARY and name != "$PARAM[where]":
            assert re.match(r"lm\.[^$]", name), f"{name}: which name is written?"
            found.add(re.sub(r"\$\w+\[[^\]]*\]", "*", name[3:]))
    for name in re.findall(r'<param name="where">(.*?)</param>', text):
        assert name == "$PARAM[where]" or re.match(r"lm\.[^$]", name), f"{name}: which name is written?"
        found |= {name[3:]} if name.startswith("lm.") else set()
    return found
