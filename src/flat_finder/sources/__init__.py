"""Site adapters. To add a site: write a module like olx.py and list it here."""

from . import olx, otodom, trojmiasto

ALL = {module.ID: module for module in (olx, otodom, trojmiasto)}
