import clsx from 'clsx';
import { Plus, RefreshCw, Search, SlidersHorizontal, Square } from 'lucide-react';
import Meter, { pricePrefix } from './Meter.jsx';
import { Button, Dot, ICON, Num } from './ui.jsx';
import { CATEGORY, zl } from '../text.js';

const SORTS = [
  ['total', 'Спершу дешевші'],
  ['ppm', 'За ціною м²'],
  ['area', 'Спершу більші'],
  ['fresh', 'Спершу нові'],
];

function Row({ item, budget, selected, onSelect }) {
  const over = item.total != null && item.total > budget;
  return (
    <div
      role="option"
      aria-selected={selected}
      onClick={onSelect}
      className="grid cursor-pointer grid-cols-[8px_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 border-b border-line px-4 py-3 transition-colors duration-100 ease-soft hover:bg-raised aria-selected:bg-panel aria-selected:shadow-[inset_2px_0_0_var(--t1)]"
    >
      <Dot kind={item.category} title={CATEGORY[item.category]} />
      <span className="truncate font-medium">
        {item.title}
        {item.fav && (
          <span className="ml-2 inline-block size-1.5 rounded-full bg-extra align-[2px]" title="В обраному" />
        )}
      </span>
      <Num className={clsx('text-right font-medium whitespace-nowrap', over && 'text-bad')}>
        {pricePrefix(item)}
        {zl(item.total)}
      </Num>
      <span className="col-start-2 truncate text-[13px] text-ink-2">
        {item.district || 'район ?'} · <Num>{item.area ?? '?'}</Num> м² · {item.rooms ?? '?'} кімн.
        {item.same_as && <span className="ml-2 text-xs text-ink-3">є дублікат</span>}
      </span>
      <Meter item={item} budget={budget} className="col-start-3 w-[72px] md:w-24" />
    </div>
  );
}

export default function ListPane({
  data,
  ui,
  setUi,
  visible,
  total,
  searchRef,
  filtersOpen,
  onToggleFilters,
  onSearch,
  onImport,
  onSelect,
}) {
  const busy = data.search.running;
  const label = busy ? 'Зупинити пошук' : 'Шукати на всіх сайтах';
  const empty =
    ui.view === 'candidate'
      ? 'Жодне оголошення ще не підтверджує всіх умов. Переглянь «Уточнити»: часто там бракує лише однієї деталі'
      : 'Прибери частину фільтрів або запусти пошук';
  return (
    <main className="flex min-h-0 min-w-0 flex-col border-line md:border-r">
      <div className="flex flex-col gap-3 border-b border-line bg-bg px-4 pt-4 pb-3">
        <div className="flex items-center gap-2">
          <label className="flex h-[34px] min-w-0 flex-1 items-center gap-2 rounded-lg border border-line-strong bg-panel px-2.5 text-ink-3 focus-within:border-accent">
            <Search {...ICON} />
            <span className="sr-only">Пошук</span>
            <input
              ref={searchRef}
              type="search"
              placeholder="Пошук"
              autoComplete="off"
              value={ui.q}
              onChange={e => setUi({ q: e.target.value })}
              className="min-w-0 flex-1 bg-transparent text-ink outline-none placeholder:text-ink-3"
            />
            <kbd className="rounded border border-b-2 border-line-strong bg-panel px-[5px] font-mono text-[11px] leading-4 text-ink-3">
              /
            </kbd>
          </label>
          <Button
            size="icon"
            className="md:hidden"
            aria-label="Фільтри"
            aria-expanded={filtersOpen}
            onClick={onToggleFilters}
          >
            <SlidersHorizontal {...ICON} />
          </Button>
          <Button size="icon" title={label} aria-label={label} onClick={onSearch}>
            {busy ? <Square {...ICON} /> : <RefreshCw {...ICON} />}
          </Button>
          <Button variant="primary" onClick={onImport}>
            <Plus {...ICON} />
            Додати
          </Button>
        </div>
        <div className="flex items-center justify-between gap-2 text-[13px] text-ink-2">
          <span>
            {visible.length} з {total}
          </span>
          <label>
            <span className="sr-only">Сортування</span>
            <select
              value={ui.sort}
              onChange={e => setUi({ sort: e.target.value })}
              className="cursor-pointer bg-transparent py-0.5 text-ink-2"
            >
              {SORTS.map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
      <div className="flex-1 md:overflow-auto" role="listbox" aria-label="Оголошення">
        {visible.map(x => (
          <Row
            key={x.key}
            item={x}
            budget={data.settings.budget}
            selected={x.key === ui.sel}
            onSelect={() => onSelect(x.key)}
          />
        ))}
        {!visible.length && (
          <div className="px-6 py-12 text-center text-ink-2">
            <b className="mb-1 block font-medium text-ink">Нічого не знайдено</b>
            {empty}
          </div>
        )}
      </div>
    </main>
  );
}
