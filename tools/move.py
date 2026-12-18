import json
import re
import subprocess
import sys
import uuid


class MoveError(Exception):
    pass


def rpc(method, **params):
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    reply = subprocess.run(["hc", "connect"], input=json.dumps(request, ensure_ascii=False) + "\n",
                           capture_output=True, encoding="utf-8", timeout=8, check=True)
    message = json.loads(reply.stdout)
    if message.get("error", {}).get("data", {}).get("kind") == "conflict":
        raise MoveError("The layout changed. Drag again.")
    if "result" not in message:
        raise MoveError("Herdr Core refused the change. Check the space and try again.")
    return message["result"]


def find(items, key):
    matches = [item for item in items if item["id"] == key]
    if len(matches) != 1:
        raise MoveError("The source or destination changed. Drag again.")
    return matches[0]


def leaves(node):
    if node["type"] == "block":
        yield node
    elif node["type"] in ("row", "column") and node["children"]:
        for child in node["children"]:
            yield from leaves(child)
    else:
        raise MoveError("Unsupported Herdr pane layout.")


def detach(parent, pane):
    for index, child in enumerate(parent["children"]):
        if child is pane:
            parent["children"].pop(index)
            pane.pop("size", None)
            return True
        if child["type"] != "block" and detach(child, pane):
            if len(child["children"]) == 1:
                remaining = child["children"][0]
                remaining.pop("size", None)
                if "size" in child:
                    remaining["size"] = child["size"]
                parent["children"][index] = remaining
            return True
    return False


def transfer(spaces, source, destination, tab, panes, pane=None):
    origin = find(spaces, source)
    target = find(spaces, destination)
    if origin is target:
        raise MoveError("Choose another space.")
    moved = find(origin["tabs"], tab)
    blocks = list(leaves(moved["root"]))
    if moved["root"]["id"] != tab or sorted(panes) != sorted(block["id"] for block in blocks):
        raise MoveError("The tab changed. Drag again.")
    block = find(blocks, pane) if pane else None
    if block and not block["content"].get("terminal"):
        raise MoveError("Drag the tab to move a mod pane.")
    if block and len(blocks) > 1:
        if not detach(moved["root"], block):
            raise MoveError("Could not separate that pane.")
        new_id = "tb" + uuid.uuid4().hex
        moved = {"id": new_id, "name": block.get("title", ""),
                 "root": {"id": new_id, "type": "row", "children": [block]}}
    else:
        origin["tabs"].remove(moved)
        if not origin["tabs"]:
            spaces.remove(origin)
    target["tabs"].append(moved)
    return moved


def move(machine, **request):
    prefix = machine + "/" if machine else ""

    def local_id(value):
        if not value.startswith(prefix) or "/" in value[len(prefix):]:
            raise MoveError("Both spaces must be on the same machine.")
        return value[len(prefix):]

    location = {"name": "herdr-app"}
    if machine:
        location["on"] = machine
    args = {k: local_id(request[k]) for k in ("source", "destination", "tab")}
    if request.get("pane"):
        args["pane"] = local_id(request["pane"])
    args["panes"] = [local_id(p) for p in request["panes"]]
    snapshot = rpc("doc.get", **location)
    moved = transfer(snapshot["value"]["spaces"], **args)
    terminals = [node["content"]["terminal"] for node in leaves(moved["root"]) if "terminal" in node["content"]]
    if any(not re.fullmatch(r"t[0-9a-z]+", t) for t in terminals):
        raise MoveError("Unexpected terminal address.")
    saved = rpc("doc.set", **location, version=snapshot["version"], value=snapshot["value"])
    result = {"tab": prefix + moved["id"]}
    # Core commits the layout atomically but stores recovery labels separately.
    labels = {"herdr.space": args["destination"], "herdr.tab": moved["id"]}
    try:
        if terminals and rpc("doc.get", **location)["version"] != saved["version"]:
            raise MoveError("Layout changed again.")
        for terminal in terminals:
            rpc("terminal.label", terminal=prefix + terminal, labels=labels)
    except (MoveError, OSError, subprocess.SubprocessError, ValueError, KeyError):
        result["warning"] = "The layout moved. Some recovery labels could be out of date."
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(move(**json.loads(sys.argv[1]))))
    except MoveError as error:
        sys.exit(str(error))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        sys.exit("Could not verify the move. Check the layout and Herdr Core connection.")
