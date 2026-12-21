"""Download real item and boss pictures to this computer for a private demo.

The pictures are copyrighted game art. They go to instance/item-pictures, which Git ignores. Do not publish them.
Usage: python -m backend.item_pictures "%USERPROFILE%\\RuneMind-Research"
"""

import argparse
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen

from .config import PROJECT_ROOT
from .research_catalog import build_catalog
from .services.pictures import file_name

SITE = "https://eldenring.fanapis.com/"
FOLDER = PROJECT_ROOT / "instance" / "item-pictures"
GROUPS = {"weapon": "weapons", "catalyst": "weapons", "shield": "shields", "talisman": "talismans", "boss": "bosses",
          "head": "armors", "chest": "armors", "arms": "armors", "legs": "armors"}
# The website calls every picture .png, but some are JPEG. The first bytes tell which one it is.
PNG_START, JPEG_START = b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"
ENDINGS = {PNG_START: ".png", JPEG_START: ".jpg"}
# The website shows one picture for two different items here, so these keep their icon.
WRONG = {"erdtree-bow", "erdtree-greatbow", "cleanrot-gauntlets", "eccentrics-manchettes", "nights-cavalry-gauntlets",
         "blue-festive-garb"}
SIZE_LIMIT = 5_000_000


def fetch(address):
    if not address.startswith(SITE):
        raise ValueError("The picture is on another website.")
    with urlopen(Request(address, headers={"User-Agent": "picture-download/1.0"}), timeout=30) as answer:
        return answer.read(SIZE_LIMIT)


def picture_addresses(group):
    """Read every page of one group and return {file name: picture address}."""
    addresses, page = {}, 0
    while rows := json.loads(fetch(f"{SITE}api/{group}?limit=100&page={page}"))["data"]:
        for row in rows:
            if row.get("image"):
                addresses.setdefault(file_name(row["name"]), row["image"])
        page += 1
    return addresses


def find_address(category, name, addresses):
    """Match the exact name. A boss such as "Glass Knight (Shield)" may also use the name before or inside the brackets."""
    names = [name]
    if category == "boss" and "(" in name:
        names += name.rstrip(")").split("(", 1)
    keys = [file_name(option) for option in names]
    return next((addresses[key] for key in keys if key in addresses and key not in WRONG), None)


def download(items, folder=FOLDER, pause=0.1):
    """Save a picture for each (category, name). Return the names without one. Saved pictures are kept."""
    groups, missing = {}, []
    for category, name in dict.fromkeys(items):
        target = Path(folder) / category / file_name(name)
        if any(target.with_suffix(ending).is_file() for ending in ENDINGS.values()):
            continue
        group = GROUPS.get(category)
        if group and group not in groups:
            groups[group] = picture_addresses(group)
        address = find_address(category, name, groups.get(group, {}))
        try:
            content = fetch(address) if address else b""
        except (OSError, ValueError):
            content = b""
        ending = next((ending for start, ending in ENDINGS.items() if content.startswith(start)), None)
        if ending is None:
            missing.append(f"{category}: {name}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.with_suffix(ending).write_bytes(content)
        time.sleep(pause)
    return missing


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("research", type=Path, help="The private RuneMind-Research folder")
    args = parser.parse_args()
    try:
        items = sorted({(row["category"], row["name"]) for row in build_catalog(args.research)[1]})
        missing = download(items)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f"{len(items) - len(missing)} of {len(items)} items and bosses have a picture in {FOLDER}.")
    if missing:
        print("These show an icon instead:", *missing, sep="\n  ")


if __name__ == "__main__":
    main()
