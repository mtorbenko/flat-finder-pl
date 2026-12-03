import clsx from 'clsx';
import { Moon, Settings, SlidersHorizontal } from 'lucide-react';
import { Button, Dot, ICON, Num } from './ui.jsx';
import { SOURCES, peopleWord, roomsText, zl } from '../text.js';

const UNKNOWN = 'Невідомо';
export const districtOf = x => x.district || UNKNOWN;

const CATEGORIES = [
  ['candidate', 'Кандидати'],
  ['review', 'Уточнити'],
  ['excluded', 'Відхилені'],
  ['fav', 'Обране'],
];

function NavButton({ pressed, onClick, dot, label, count }) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className="flex h-8 cursor-pointer items-center gap-2.5 rounded-lg px-2 text-left text-ink-2 transition-colors duration-150 ease-soft hover:bg-raised hover:text-ink aria-pressed:bg-raised aria-pressed:text-ink aria-pressed:shadow-[inset_0_0_0_1px_var(--line)] md:h-[34px]"
    >
      {dot && <Dot kind={dot} />}
      <span className="min-w-0 flex-1 truncate">{label}</span>
      <span className="font-mono text-xs text-ink-3">{count}</span>
    </button>
  );
}

const FilterGroup = ({ title, open, children }) => (
  <div className={clsx(open ? 'block' : 'hidden', 'md:block')}>
    <h2 className="mb-2 px-2 text-xs font-medium text-ink-3">{title}</h2>
    {children}
  </div>
);

const Live = ({ on }) => (
  <span className={clsx('mt-[5px] size-1.5 flex-none rounded-full', on ? 'animate-live bg-ok' : 'bg-ink-3')} />
);

function Status({ search, ai }) {
  const aiLine = !ai.enabled
    ? 'AI вимкнено, увімкни його в налаштуваннях'
    : ai.error
      ? `AI зупинився: ${ai.error}. Не перевірено: ${ai.pending}`
      : ai.running
        ? `AI перевіряє оголошення, залишилось ${ai.pending}`
        : `AI-розбір · ${ai.provider || 'увімкнено'}`;
  const errors = search.errors || [];
  return (
    <>
      <div className="flex items-start gap-2">
        <Live on={search.running} />
        <span>
          {search.message || 'Натисни кнопку пошуку, щоб знайти оголошення'}
          {search.updated ? ` · ${search.updated}` : ''}
        </span>
      </div>
      <div className="flex items-start gap-2">
        <Live on={ai.running} />
        <span>{aiLine}</span>
      </div>
      {errors.length > 0 && (
        <details className="pl-3.5">
          <summary className="cursor-pointer text-warn">Проблеми під час пошуку: {errors.length}</summary>
          <pre className="mt-2 max-h-[200px] overflow-auto font-mono text-[11px] whitespace-pre-wrap text-ink-2">
            {errors.join('\n')}
          </pre>
        </details>
      )}
    </>
  );
}

export default function Sidebar({ data, ui, setUi, pool, open, onCriteria, onPrefs, onTheme }) {
  const { items, settings: s } = data;
  const city = data.cities.find(c => c.id === s.city);
  const counts = { candidate: 0, review: 0, excluded: 0, fav: 0 };
  for (const x of items) {
    counts[x.category] += 1;
    if (x.fav) counts.fav += 1;
  }
  const districts = [...new Set(items.map(districtOf))].sort((a, b) =>
    a === UNKNOWN ? 1 : b === UNKNOWN ? -1 : a.localeCompare(b),
  );
  const sources = [...new Set(items.map(x => x.source))].sort();
  const toggleDistrict = d =>
    setUi({ districts: ui.districts.includes(d) ? ui.districts.filter(x => x !== d) : [...ui.districts, d] });
  const filter = (key, label) => (
    <label className="flex h-8 cursor-pointer items-center gap-2.5 rounded-lg px-2 text-ink-2 hover:bg-raised">
      <input
        type="checkbox"
        className="size-3.5"
        checked={ui[key]}
        onChange={e => setUi({ [key]: e.target.checked })}
      />
      {label}
    </label>
  );
  return (
    <aside className="flex flex-col gap-4 border-b border-line p-4 md:gap-6 md:overflow-auto md:border-r md:border-b-0 md:px-4 md:py-5">
      <div>
        <h1 className="text-[17px] leading-[22px] font-semibold">Квартири · {city ? city.name : ''}</h1>
        <p className="mt-1 text-[13px] text-ink-2">
          Для {peopleWord(s.people)}, до <Num>{zl(s.budget)}</Num> за все · {roomsText(s.rooms)} кімн. · від{' '}
          <Num>{s.min_area}</Num> м²
        </p>
        <div className="mt-2 flex flex-wrap gap-1.5">
          <Button size="sm" onClick={onCriteria}>
            <SlidersHorizontal {...ICON} />
            Критерії
          </Button>
          <Button size="sm" onClick={onPrefs}>
            <Settings {...ICON} />
            Налаштування
          </Button>
        </div>
      </div>

      <div>
        <h2 className="mb-2 px-2 text-xs font-medium text-ink-3">Оголошення</h2>
        <div
          className="flex flex-row flex-wrap gap-1 md:flex-col md:flex-nowrap md:gap-0.5"
          role="group"
          aria-label="Категорії"
        >
          {CATEGORIES.map(([id, label]) => (
            <NavButton
              key={id}
              dot={id}
              label={label}
              count={counts[id]}
              pressed={ui.view === id}
              onClick={() => setUi({ view: id, districts: [] })}
            />
          ))}
        </div>
      </div>

      <FilterGroup title="Райони" open={open}>
        <div className="flex flex-col gap-0.5" role="group" aria-label="Райони">
          <NavButton
            label="Усі райони"
            count={pool.length}
            pressed={!ui.districts.length}
            onClick={() => setUi({ districts: [] })}
          />
          {districts.map(d => (
            <NavButton
              key={d}
              label={d}
              count={pool.filter(x => districtOf(x) === d).length}
              pressed={ui.districts.includes(d)}
              onClick={() => toggleDistrict(d)}
            />
          ))}
        </div>
      </FilterGroup>

      <FilterGroup title="Умови" open={open}>
        <div className="flex flex-col gap-0.5">
          {filter('dish', 'Є посудомийка')}
          {filter('bath', 'Є ванна')}
          {filter('known', 'Відома сума')}
        </div>
      </FilterGroup>

      <FilterGroup title="Джерело" open={open}>
        <div className="flex flex-col gap-0.5" role="group" aria-label="Джерела">
          <NavButton label="Усі джерела" count="" pressed={!ui.source} onClick={() => setUi({ source: '' })} />
          {sources.map(src => (
            <NavButton
              key={src}
              label={SOURCES[src] || src}
              count={pool.filter(x => x.source === src).length}
              pressed={ui.source === src}
              onClick={() => setUi({ source: src })}
            />
          ))}
        </div>
      </FilterGroup>

      <div className="flex flex-col gap-2 text-xs text-ink-3 md:mt-auto">
        <Status search={data.search} ai={data.ai} />
        <div className="flex justify-end">
          <Button variant="ghost" size="icon-sm" aria-label="Змінити тему" title="Тема" onClick={onTheme}>
            <Moon {...ICON} />
          </Button>
        </div>
      </div>
    </aside>
  );
}
