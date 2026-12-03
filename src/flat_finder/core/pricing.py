"""Read rent, fees and equipment from Polish listing text. No files, network or browser."""

import html
import re
import time
import unicodedata

from .cities import DEFAULT, detect_district
from .errors import note


def clean(s):
    s = re.sub(r'<script\b[^>]*>.*?</script>', ' ', str(s), flags=re.S | re.I)
    return re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', s))).strip()


def norm(s):
    return ''.join(
        c for c in unicodedata.normalize('NFKD', clean(s).lower().replace('ł', 'l')) if not unicodedata.combining(c)
    )


def amount(s):
    return float(s.replace(' ', '').replace('\xa0', '').replace(',', '.'))


NUM = r'(\d{1,3}(?:[ \xa0]\d{3})+|\d{2,5})(?:[,.](\d{2}))?'


def money_match(t, label):
    return re.search(
        label
        + r'\s*(?:(?:wynosi|to|:|=|–|-|ok\.?|okolo|srednio|zaledwie|jedynie|tylko|—|\(lato\)|zima|latem)\s*)*'
        + NUM,
        t,
        re.I,
    )


def money_after(t, label):
    m = money_match(t, label)
    return amount(m.group(1)) + (int(m.group(2)) / 100 if m.group(2) else 0) if m else None


def seasonal_fees(t):
    # Restrict extraction to an explicit administrative-fee clause.
    start = re.search(r'oplaty administracyjne|czynsz administracyjny', t)
    if not start:
        return {}, ''
    clause = re.split(r'energia|prad|kaucja|opcjonalnie|internet|parking', t[start.end() :], maxsplit=1)[0][:220]
    values = {}
    for season, word in [('summer', r'latem|lato'), ('winter', r'zima|zimowym')]:
        m = re.search(NUM + r'\s*(?:zl|pln)?\s*(?:w sezonie\s+)?(?:' + word + r')\b', clause)
        if not m:
            m = re.search(r'\b(?:' + word + r')\b\)?\s*(?::|ok\.?|okolo|–|-)?\s*' + NUM, clause)
        if m:
            values[season] = amount(m.group(1)) + (int(m.group(2)) / 100 if m.group(2) else 0)
    return values, clause


def _money(match):
    return amount(match.group(1)) + (int(match.group(2)) / 100 if match.group(2) else 0)


def extract(title, description, rent=None, area=None, rooms=None, location='', url='', city=DEFAULT):
    """Facts found in the text. Unknown costs stay unknown: nothing is assumed to be free."""
    t = norm(description)
    context = norm(title + ' ' + location + ' ' + description)
    district = detect_district(city, title + ' ' + location + ' ' + description)
    if area is None:
        m = re.search(r'(\d+(?:[,.]\d+)?)\s*m(?:2|²|kw)', context)
        area = amount(m.group(1)) if m else None
    if rooms is None:
        m = re.search(r'\b([1-9])[- ]*(?:pokoj|pok\b)', context)
        rooms = int(m.group(1)) if m else (1 if 'kawalerka' in context else None)
    described_rent = money_after(t, r'(?:czynsz najmu|czynsz dla wlascicieli|odstepne|wynajem|cena najmu)')
    if described_rent is not None:
        rent = max(rent or 0, described_rent)
    fee_match = money_match(
        t, r'czynsz(?:\s+administracyjny|\s*\(dodatkowo\)|\s+do\s+(?:spoldzielni|wspolnoty))?(?!\s+najmu)'
    )
    if fee_match is None:
        fee_match = money_match(t, r'(?:oplaty(?: administracyjne| eksploatacyjne| dodatkowe)?|rachunki)')
    admin = _money(fee_match) if fee_match else None
    fee_evidence = t[fee_match.start() : fee_match.end() + 60] if fee_match else ''
    seasonal, season_evidence = seasonal_fees(t)
    if seasonal:
        admin = max(seasonal.values())
        fee_evidence = season_evidence
    optional_costs = []
    parking = re.search(r'opcjonaln(?:ie|e)[^.]{0,100}?(?:miejsce postojowe|parking)[^\d.]{0,30}' + NUM, t)
    if parking:
        optional_costs.append({'label': 'parking', 'amount': _money(parking)})
    approximate = bool(re.search(r'\bok\.?|okolo|srednio|usrednia', fee_evidence))
    unknown = []
    if (
        re.search(r'\+\s*prad\b|(?:prad|energia elektryczna)\s*[:–-]?\s*(?:wedlug|wg|rozliczany|platna dodatkowo)', t)
        and money_after(t, r'(?:prad|energia elektryczna)') is None
    ):
        unknown.append('electricity')
    deposit = money_after(t, r'kaucja(?: zwrotna)?')
    if deposit is None and rent is not None:
        # "kaucja w wysokości jednomiesięcznego czynszu": the deposit is named in months of rent.
        months = re.search(r'kaucj\w*[^.\d]{0,60}?\b(jedno|dwu|trzy|1|2|3)[- ]?miesieczn', t)
        if months:
            deposit = rent * {'jedno': 1, 'dwu': 2, 'trzy': 3}.get(
                months.group(1), int(months.group(1)) if months.group(1).isdigit() else 1
            )
    all_in = bool(
        re.search(r'(?:wszystkie oplaty|media i czynsz|czynsz i media)\s+(?:sa\s+)?w(?:liczone w)?\s+cen(?:ie|e)', t)
    ) and not bool(re.search(r'\bnie\b|dodatkowo|wedlug zuzycia', t))
    extras = []
    for label, pattern in [('electricity', r'(?:prad|energia elektryczna)'), ('gas', 'gaz'), ('internet', 'internet')]:
        value = money_after(t, pattern)
        if value is not None:
            extras.append({'label': label, 'amount': value})
    known_extra = sum(e['amount'] for e in extras)
    total = rent + (0 if all_in else (admin or 0) + known_extra) if rent is not None else None
    seasonal_totals = (
        {k: rent + v + known_extra for k, v in seasonal.items()} if rent is not None and not all_in else {}
    )
    mentioned = bool(re.search(r'\bzmywark\w*', t))
    denied = bool(re.search(r'(?:bez|brak|nie ma|nie jest wyposazone)[^.]{0,90}zmywark', t))
    per_person = bool(re.search(r'za osobe|od osoby', t))

    flags = [note('short_term')] if re.search(r'krotkoterminow|za dobe|za noc', context) else []
    notes = []
    if seasonal:
        notes.append(note('seasonal_max'))
    if unknown:
        notes.append(note('unknown_costs', items=unknown))
    if approximate:
        notes.append(note('approximate'))
    if not all_in:
        notes.append(note('total_unknown'))
    if per_person:
        notes.append(note('per_person_rate'))
    return dict(
        title=title,
        description=clean(description),
        url=url,
        city=city,
        district=district,
        location=location,
        area=area,
        rooms=rooms,
        rent=rent,
        admin=admin,
        extras=extras,
        deposit=deposit,
        total=total,
        seasonal_admin=seasonal,
        seasonal_totals=seasonal_totals,
        optional_costs=optional_costs,
        all_included=all_in,
        exact=all_in and not approximate and not unknown,
        approximate=approximate,
        fee_evidence=fee_evidence,
        unknown_utilities=unknown,
        dishwasher=False if denied else True if mentioned else None,
        bathtub=bool(re.search(r'\bwann\w*', t)),
        per_person=per_person,
        flags=flags,
        notes=notes,
        checked=time.strftime('%Y-%m-%d %H:%M'),
    )
