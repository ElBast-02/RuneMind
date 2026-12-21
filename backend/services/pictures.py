"""Choose the picture for an item or boss: the real one if it is on this computer, else a free icon."""

import re
import unicodedata
from pathlib import Path

from flask import current_app, url_for

ICONS = Path(__file__).resolve().parent.parent / "static" / "images" / "icons"


def file_name(text):
    """Turn a name into a safe file name: "Radagon's Soreseal" becomes "radagons-soreseal"."""
    # Curly apostrophes are not ASCII, so they disappear together with the accents.
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold().replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def real_picture(category, name):
    """The path of a downloaded picture inside the picture folder, or None."""
    if not current_app.config["RESEARCH_CATALOG_ENABLED"]:
        return None
    paths = (f"{file_name(category)}/{file_name(name)}{ending}" for ending in (".png", ".jpg"))
    return next((path for path in paths if (Path(current_app.config["PICTURE_FOLDER"]) / path).is_file()), None)


def icon(category, item_type=None):
    """The icon for the item's type, such as Katana. Without one, the icon for its category."""
    for name in (file_name(item_type or ""), file_name(category)):
        if name and (ICONS / f"{name}.svg").is_file():
            return f"images/icons/{name}.svg"
    return None


def picture_url(category, name, item_type=None):
    if path := real_picture(category, name):
        return url_for("equipment.picture", path=path)
    found = icon(category, item_type)
    return url_for("static", filename=found) if found else None
