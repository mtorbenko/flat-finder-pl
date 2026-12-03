"""What every site adapter provides. The shared loop in collector.py owns pauses, limits and stopping.

A browser adapter (kind = 'browser') is a module with:
    ID, LABEL, KIND, HOSTS, NEXT_LINK
    jobs(city, s)      -> [(place label, search URL, district name or None)]
    canonical(url)     -> clean listing URL, or None if it is not a listing of this site
    capture(page)      -> dict(title, price, description, facts, location)

An http adapter (kind = 'http') is a module with:
    ID, LABEL, KIND, HOSTS
    jobs(city, s)      -> as above
    links(html)        -> listing URLs on a search page
    parse(html, url)   -> dict(title, description, rent, area, rooms, location, url)
"""

ROOM_WORDS = {1: 'one', 2: 'two', 3: 'three', 4: 'four'}


class Blocked(RuntimeError):
    """The site asked to confirm access. The collector stops this site; nothing is bypassed."""


def targets(city, s, site):
    """Searches this site can narrow to a district: [(district name, site id)], one per id even when
    two chosen districts share it. Also says whether a city-wide search is needed for the rest."""
    chosen = [city['by_name'][name] for name in s['districts']]
    own, seen = [], set()
    for district in chosen:
        ids = district.get(site) or []
        for site_id in [ids] if isinstance(ids, str) else ids:
            if site_id not in seen:
                seen.add(site_id)
                own.append((district['name'], site_id))
    return own, not chosen or any(not d.get(site) for d in chosen)
