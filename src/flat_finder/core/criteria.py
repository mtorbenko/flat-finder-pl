"""Check a listing's facts against the user's criteria.

Facts never change after parsing; this step is cheap and runs on every read, so a
settings change applies to stored listings at once. Reasons are codes, not text.
"""

from .errors import note


def category(item):
    return 'excluded' if item['status'] == 'excluded' else 'review' if item['reasons'] else 'candidate'


def evaluate(item, s):
    """Set item['reasons'], item['warnings'] and item['status'] for settings s. Returns the item."""
    area, rooms, total, district = item.get('area'), item.get('rooms'), item.get('total'), item.get('district')
    budget, min_area, allowed, wanted = s['budget'], s['min_area'], s['rooms'], s['districts']
    rooms_ok = rooms is not None and (rooms in allowed or (rooms >= 4 and 4 in allowed))
    wrong_district = bool(wanted) and district is not None and district not in wanted
    no_dishwasher = s['require_dishwasher'] and item.get('dishwasher') is False

    reasons = list(item.get('flags', []))
    if wanted and not district:
        reasons.append(note('district_unknown'))
    elif wrong_district:
        reasons.append(note('district_not_selected', district=district))
    if area is None:
        reasons.append(note('area_unknown'))
    elif area < min_area:
        reasons.append(note('area_small', min=min_area))
    if rooms is None:
        reasons.append(note('rooms_unknown'))
    elif not rooms_ok:
        reasons.append(note('rooms_mismatch', rooms=allowed))
    if s['require_dishwasher'] and not item.get('dishwasher'):
        reasons.append(note('no_dishwasher'))
    if s['require_bathtub'] and not item.get('bathtub'):
        reasons.append(note('no_bathtub'))
    if total is None:
        reasons.append(note('rent_unknown'))
    elif total > budget:
        reasons.append(note('over_budget', budget=budget))
    if item.get('admin') is None and not item.get('all_included'):
        reasons.append(note('no_admin'))
    if item.get('per_person'):
        reasons.append(note('per_person'))
    item['reasons'] = reasons
    item['warnings'] = [note('ask_people', people=s['people']), *item.get('notes', [])]
    rejected = (
        (area is not None and area < min_area)
        or (rooms is not None and not rooms_ok)
        or (total is not None and total > budget)
        or wrong_district
        or no_dishwasher
    )
    item['status'] = 'excluded' if rejected else 'review'
    return item
