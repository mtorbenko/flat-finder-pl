"""One listing from raw text to a checked item. AI is applied later, from one queue."""

from . import paths
from . import settings as user_settings
from .core.criteria import evaluate
from .core.pricing import extract


def analyze(title, description, rent=None, area=None, rooms=None, location='', url='', city=None):
    s = user_settings.load(paths.ROOT)
    return evaluate(extract(title, description, rent, area, rooms, location, url, city or s['city']), s)
