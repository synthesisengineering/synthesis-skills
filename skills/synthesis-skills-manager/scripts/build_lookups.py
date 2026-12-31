"""Make synthesis/lookups.txt: the POST operations of Google's services that only look something up.

    python3 skills/synthesis-skills-manager/scripts/build_lookups.py            print what it would add and remove
    python3 skills/synthesis-skills-manager/scripts/build_lookups.py --write    write it

The send guard lets a POST to one of these go with no code (synthesis/sends.py). What only looks something up is Google's
own word: for every operation it publishes which keys (OAuth scopes) open it. No name and no word is judged here:

* A view-only key opens every GET of its service, is refused by at least one of the service's operations, and opens no
  change (PUT, PATCH, DELETE) there. Google's lists have slips, a DELETE open to a key named read-only, so a key that
  opens fewer than one change for every twenty GETs across all of Google still counts, only not in a collection where
  it opens a change.
* A POST that every view-only key of its service opens is a lookup. Stable versions only (v1, v2).

NOT_LOOKUPS names what passes that rule and still does more. Read each line a run prints before you write the table: an
operation you doubt goes there, with its reason. An entry whose service does not answer stays.
"""

import argparse
import collections
import concurrent.futures
import http.client
import json
import re
import sys
import textwrap
import urllib.parse
import urllib.request
from pathlib import Path

TABLE = Path(__file__).resolve().parents[3] / "synthesis" / "lookups.txt"
SERVICES = "https://www.googleapis.com/discovery/v1/apis"  # where Google lists the description of each service
CHANGE = ("PUT", "PATCH", "DELETE")
NOT_LOOKUPS = {
    "bigquery.jobs.query": "the SQL it is sent can also change data",
    "gmail.users.watch": "it turns on notices of what arrives in a mailbox",
    "gmail.users.stop": "it turns those notices off",
}
HEADER = """\
# POST operations that only look something up, as the service itself publishes; {name} stands for one part of the path.
# The send guard lets a POST to one of these go with no code. Made by skills/synthesis-skills-manager/scripts/build_lookups.py,
# never by hand: what your own services look up goes into the setting `lookups` (synthesis-message-guard, references/config.md).
"""
Operation = collections.namedtuple("Operation", "name method keys address says")


def fetched(url):
    with urllib.request.urlopen(url, timeout=30) as answer:
        return json.load(answer)


def operations(node, base):
    """Every operation of a service's description, those of the collections in it included."""
    for m in (node.get("methods") or {}).values():
        yield Operation(m["id"], m["httpMethod"], frozenset(m.get("scopes") or ()), base + (m.get("flatPath") or m["path"]),
                        m.get("description") or "")
    for inner in (node.get("resources") or {}).values():
        yield from operations(inner, base)


def described(item):
    """(a service's version, its operations), or None in their place where its description can't be read."""
    try:
        said = fetched(item["discoveryRestUrl"])
        return item["id"], list(operations(said, said.get("rootUrl", "") + said.get("servicePath", "")))
    except (OSError, ValueError, KeyError, http.client.HTTPException):
        return item["id"], None


def lookups(services):
    """{address: what its service says of it} of each POST that only looks something up."""
    opens = collections.Counter((key, op.method in CHANGE) for ops in services.values() for op in ops if op.method != "POST" for key in op.keys)
    found = {}
    for service, ops in services.items():
        gets = [op.keys for op in ops if op.method == "GET"]
        if not gets or not re.fullmatch(r"v\d+", service.split(":")[1]):
            continue
        slips = collections.defaultdict(set)  # {collection: the keys that open a change in it}
        for op in ops:
            slips[op.name.rpartition(".")[0]] |= op.keys if op.method in CHANGE else set()
        here = set().union(*slips.values())
        view = {key for key in frozenset.intersection(*gets) if any(key not in op.keys for op in ops)
                and (key not in here or opens[key, True] * 20 < opens[key, False])}
        found.update({op.address: op.says for op in ops if op.method == "POST" and view and view <= op.keys
                      and not view & slips[op.name.rpartition(".")[0]] and op.name not in NOT_LOOKUPS})
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description="Make the send guard's table of lookups from what Google publishes for each of its services.")
    parser.add_argument("--write", action="store_true", help="write the table; without it, only print what would change")
    args = parser.parse_args(argv)
    try:
        listed = fetched(SERVICES)["items"]
    except (OSError, ValueError, KeyError, http.client.HTTPException) as error:
        print(f"cannot continue: Google's list of services can't be read ({error})")
        return 2
    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        services = dict(pool.map(described, listed))
    silent = {urllib.parse.urlsplit(item["discoveryRestUrl"]).netloc for item in listed if services[item["id"]] is None}
    new = lookups({service: ops for service, ops in services.items() if ops})
    old = {line for line in TABLE.read_text(encoding="utf-8").splitlines() if line.startswith("https://")} if TABLE.is_file() else set()
    kept = {address for address in old - set(new) if urllib.parse.urlsplit(address).netloc in silent}
    for address in sorted(set(new) - old):
        print(f"+ {address}\n    {textwrap.shorten(new[address], 300)}")
    for address in sorted(old - set(new) - kept):
        print(f"- {address}")
    print(f"{len(new) + len(kept)} lookups, from {sum(ops is not None for ops in services.values())} descriptions; no answer from "
          f"{', '.join(sorted(silent)) or 'none'}")
    if args.write:
        TABLE.write_text(HEADER + "".join(f"{address}\n" for address in sorted(set(new) | kept)), encoding="utf-8")
        print(f"wrote {TABLE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
