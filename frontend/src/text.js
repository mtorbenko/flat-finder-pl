// The server sends codes; all wording for them lives here.

const number = new Intl.NumberFormat('pl-PL', { maximumFractionDigits: 0 });
export const zl = n => (n == null ? '—' : `${number.format(n)} zł`);
export const plain = n => number.format(n);

export function roomsText(rooms) {
  const labels = rooms.map(n => (n === 4 ? '4+' : String(n)));
  const inRow = rooms.every((v, i) => !i || v - rooms[i - 1] === 1);
  return labels.length > 1 && inRow ? `${labels[0]}–${labels[labels.length - 1]}` : labels.join(', ');
}

export const peopleWord = n => ({ 1: 'одного', 2: 'двох', 3: 'трьох', 4: 'чотирьох' })[n] || `${n} осіб`;

const COSTS = { electricity: 'електрика', gas: 'газ', internet: 'інтернет', parking: 'паркомісце' };
export const costLabel = label => COSTS[label] || label;

export const SOURCES = { olx: 'OLX', otodom: 'Otodom', trojmiasto: 'Trojmiasto', manual: 'Додано вручну' };
export const CATEGORY = { candidate: 'Кандидат', review: 'Потрібно уточнити', excluded: 'Не проходить' };
export const CONTACTS = {
  '': 'Ще не звертався',
  written: 'Написав',
  called: 'Дзвонив',
  viewing: 'Домовився про перегляд',
  declined: 'Відмова',
};

const NOTES = {
  rejected_by_hand: () => 'Відхилено вручну',
  short_term: () => 'Короткострокова оренда — уточнити період і тариф',
  district_shared: p => `${p.site} об’єднує цей район з ${p.other} — уточнити за адресою`,
  district_unknown: () => 'Район не підтверджено',
  district_not_selected: p => `Район ${p.district} не вибрано`,
  area_unknown: () => 'Площа невідома',
  area_small: p => `Менше ${p.min} м²`,
  rooms_unknown: () => 'Кількість кімнат невідома',
  rooms_mismatch: p => `Потрібно ${roomsText(p.rooms)} кімн.`,
  no_dishwasher: () => 'Посудомийка не підтверджена',
  no_bathtub: () => 'Ванна не підтверджена',
  rent_unknown: () => 'Орендна плата невідома',
  over_budget: p => `Понад ${zl(p.budget)}`,
  no_admin: () => 'Адмінплатіж не вказано',
  per_person: () => 'Ціна за особу потребує перевірки',
  ask_people: p =>
    `Уточнити доступність зараз і платежі саме для ${p.people} ${p.people === 1 ? 'мешканця' : 'мешканців'}`,
  seasonal_max: () => 'Для бюджету взято найбільший сезонний платіж; сезонні підсумки показано окремо',
  unknown_costs: p => `Не включено в підсумок: ${p.items.map(costLabel).join(', ')} — суму не вказано`,
  approximate: () => 'Платежі в описі приблизні або усереднені за рік',
  total_unknown: () => 'Повна сума невідома: уточнити всі комунальні, інтернет і обов’язкові доплати',
  per_person_rate: () => 'Є тариф за особу — потрібен перерахунок',
  ai_rent_differs: p => `AI знайшов іншу орендну плату (${zl(p.rent)}); використано ціну оголошення`,
  ai_total_mismatch: p => `Підсумок AI ${zl(p.claimed)} не збігся з розрахунком ${zl(p.total)}`,
  ai_pending: () => 'AI ще не перевірив це оголошення',
};
export const noteText = n => (NOTES[n.code] ? NOTES[n.code](n) : n.code);

const FIELDS = {
  budget: 'Бюджет',
  people: 'Мешканців',
  min_area: 'Мінімальна площа',
  rooms: 'Кімнати',
  rent: 'Оренда',
};
const ERRORS = {
  number_needed: p => `${FIELDS[p.field] || p.field}: потрібне число`,
  out_of_range: p => `${FIELDS[p.field] || p.field}: від ${p.min} до ${p.max}`,
  rooms_needed: () => 'Вибери хоча б одну кількість кімнат',
  unknown_city: () => 'Невідоме місто',
  search_running: () => 'Зачекай, поки завершиться пошук, або зупини його',
  description_needed: () => 'Встав опис оголошення',
  bad_link: () => 'Потрібне посилання, що починається з http',
  forbidden: () => 'Запит відхилено',
  too_large: () => 'Завеликий запит',
  text: p => p.text,
};
export const errorText = (code, params = {}) => (ERRORS[code] ? ERRORS[code](params) : 'Не вдалося виконати');
