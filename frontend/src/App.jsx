import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { get, post } from './api.js';
import clsx from 'clsx';
import { perMeter } from './components/Meter.jsx';
import Sidebar, { districtOf } from './components/Sidebar.jsx';
import ListPane from './components/ListPane.jsx';
import Detail from './components/Detail.jsx';
import ImportForm from './components/ImportForm.jsx';
import CriteriaForm from './components/CriteriaForm.jsx';
import Preferences from './components/Preferences.jsx';

/* Per-browser conveniences only: the chosen tab, filters and theme. Everything else lives on the server. */
const stored = (key, fallback) => {
  try {
    return JSON.parse(localStorage.getItem(`ff.${key}`)) ?? fallback;
  } catch {
    return fallback;
  }
};
const store = (key, value) => {
  try {
    localStorage.setItem(`ff.${key}`, JSON.stringify(value));
  } catch {
    /* private window */
  }
};
const isMobile = () => matchMedia('(max-width:900px)').matches;

const UI_DEFAULTS = {
  view: 'candidate',
  q: '',
  sort: 'total',
  source: '',
  districts: [],
  dish: false,
  bath: false,
  known: false,
  sel: null,
};
const SORTS = {
  total: (a, b) => (a.total ?? 1e9) - (b.total ?? 1e9),
  ppm: (a, b) => (perMeter(a) ?? 1e9) - (perMeter(b) ?? 1e9),
  area: (a, b) => (b.area ?? 0) - (a.area ?? 0),
  fresh: (a, b) => String(b.first_seen).localeCompare(String(a.first_seen)),
};

function applyTheme(theme) {
  if (theme) document.documentElement.dataset.theme = theme;
  else delete document.documentElement.dataset.theme;
}

/* Older versions kept favourites and rejections in the browser; hand them to the server once. */
async function moveOldMarks() {
  const fav = stored('favs', []);
  const rejected = stored('rejected', stored('hidden', []));
  if (!fav.length && !rejected.length) return;
  await post('/api/marks/import', { fav, rejected });
  ['favs', 'rejected', 'hidden'].forEach(key => localStorage.removeItem(`ff.${key}`));
}

export default function App() {
  const [data, setData] = useState(null);
  const [offline, setOffline] = useState(false);
  const [ui, setUiState] = useState(() => ({
    ...UI_DEFAULTS,
    ...stored('ui', {}),
    sel: isMobile() ? null : (stored('ui', {}).sel ?? null),
  }));
  const [mode, setMode] = useState('view'); // view | import | criteria | prefs
  const [filtersOpen, setFiltersOpen] = useState(false);
  const searchRef = useRef(null);

  const setUi = useCallback(
    patch =>
      setUiState(current => {
        const next = { ...current, ...patch };
        store('ui', next);
        return next;
      }),
    [],
  );

  const refresh = useCallback(async () => {
    try {
      setData(await get('/api/state'));
      setOffline(false);
    } catch {
      setOffline(true);
    }
  }, []);

  useEffect(() => {
    applyTheme(stored('theme', null));
    moveOldMarks()
      .catch(() => {})
      .finally(refresh);
  }, [refresh]);

  const busy = data && (data.search.running || data.ai.running);
  useEffect(() => {
    const timer = setInterval(
      () => {
        if (!document.hidden) refresh();
      },
      busy ? 2500 : 15000,
    );
    const onShow = () => {
      if (!document.hidden) refresh();
    };
    document.addEventListener('visibilitychange', onShow);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', onShow);
    };
  }, [busy, refresh]);

  const items = data ? data.items : [];
  const pool = useMemo(() => items.filter(x => (ui.view === 'fav' ? x.fav : x.category === ui.view)), [items, ui.view]);
  const visible = useMemo(() => {
    const q = ui.q.trim().toLowerCase();
    return pool
      .filter(
        x =>
          (!ui.districts.length || ui.districts.includes(districtOf(x))) &&
          (!ui.source || x.source === ui.source) &&
          (!ui.dish || x.dishwasher) &&
          (!ui.bath || x.bathtub) &&
          (!ui.known || x.total != null) &&
          (!q || `${x.title} ${x.description} ${x.district || ''}`.toLowerCase().includes(q)),
      )
      .sort(SORTS[ui.sort] || SORTS.total);
  }, [pool, ui]);

  // On a wide screen something is always open; on a phone the list stays on top until a tap.
  const selectedKey =
    mode === 'view' && !isMobile() && !visible.some(x => x.key === ui.sel) ? (visible[0]?.key ?? null) : ui.sel;
  const selected = items.find(x => x.key === selectedKey) || null;

  const select = useCallback(
    key => {
      const target = items.find(x => x.key === key);
      setMode('view');
      setUi(
        target && !visible.some(x => x.key === key)
          ? { sel: key, view: target.category, districts: [], source: '', q: '' }
          : { sel: key },
      );
    },
    [items, visible, setUi],
  );

  const mark = useCallback(
    async patch => {
      if (!selected) return;
      const key = selected.key;
      if (patch.rejected !== undefined) {
        // move on to the neighbour, as the row leaves this list
        const index = visible.findIndex(x => x.key === key);
        const next = visible[index + 1] || visible[index - 1];
        setUi({ sel: isMobile() || !next ? null : next.key });
      }
      setData(current => ({ ...current, items: current.items.map(x => (x.key === key ? { ...x, ...patch } : x)) }));
      await post('/api/mark', { key, ...patch }).catch(() => {});
      refresh();
    },
    [selected, visible, setUi, refresh],
  );

  const toggleSearch = useCallback(async () => {
    await post(data.search.running ? '/api/stop' : '/api/search').catch(() => {});
    refresh();
  }, [data, refresh]);

  useEffect(() => {
    function onKey(event) {
      const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
      if (typing || event.metaKey || event.ctrlKey || event.altKey) {
        if (event.key === 'Escape' && document.activeElement === searchRef.current) searchRef.current.blur();
        return;
      }
      const index = visible.findIndex(x => x.key === selectedKey);
      const move = to => {
        event.preventDefault();
        if (visible.length) select(visible[Math.max(0, Math.min(visible.length - 1, to))].key);
      };
      if (event.key === '/') {
        event.preventDefault();
        searchRef.current?.focus();
      } else if (event.key === 'j' || event.key === 'ArrowDown') move(index + 1);
      else if (event.key === 'k' || event.key === 'ArrowUp') move(index - 1);
      else if (mode !== 'view' || !selected) return;
      else if (event.key === 'f' && !selected.rejected) mark({ fav: !selected.fav });
      else if (event.key === 'h' && (selected.rejected || selected.category !== 'excluded'))
        mark({ rejected: !selected.rejected });
      else if (event.key === 'o' && selected.url) window.open(selected.url, '_blank', 'noopener');
      else if (event.key === 'Escape' && isMobile()) setUi({ sel: null });
    }
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [visible, selectedKey, selected, mode, select, mark, setUi]);

  useEffect(() => {
    document.querySelector('[role="option"][aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [selectedKey]);

  if (!data)
    return (
      <div className="flex h-full items-center justify-center p-8 text-center text-ink-2">
        {offline ? 'Сервер недоступний. Запусти програму ще раз' : 'Завантаження'}
      </div>
    );

  const toggleTheme = () => {
    const current = document.documentElement.dataset.theme;
    const dark = current ? current === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    const next = dark ? 'light' : 'dark';
    store('theme', next);
    applyTheme(next);
  };
  const closePanel = () => setMode('view');
  const showImported = async key => {
    const fresh = await get('/api/state');
    const added = fresh.items.find(x => x.key === key);
    setData(fresh);
    setMode('view');
    setUi({ sel: key, view: added ? added.category : 'review', districts: [], source: '', q: '' });
  };
  const afterChange = () => refresh();
  const showDetail = mode !== 'view' || (selected && isMobile());

  return (
    <div className="mx-auto max-w-[1680px] md:grid md:h-screen md:grid-cols-[220px_minmax(320px,1fr)_minmax(360px,1fr)] lg:grid-cols-[248px_minmax(360px,1fr)_minmax(400px,1.15fr)]">
      <Sidebar
        data={data}
        ui={ui}
        setUi={setUi}
        pool={pool}
        open={filtersOpen}
        onCriteria={() => setMode('criteria')}
        onPrefs={() => setMode('prefs')}
        onTheme={toggleTheme}
      />
      <ListPane
        data={data}
        ui={{ ...ui, sel: selectedKey }}
        setUi={setUi}
        visible={visible}
        total={items.length}
        searchRef={searchRef}
        filtersOpen={filtersOpen}
        onToggleFilters={() => setFiltersOpen(open => !open)}
        onSearch={toggleSearch}
        onImport={() => setMode('import')}
        onSelect={select}
      />
      {/* On a phone the panel is a sheet over the list; on a wide screen it is the third column. */}
      <section
        aria-live="polite"
        className={clsx(
          'relative min-w-0 overflow-auto bg-panel max-md:fixed max-md:inset-0 max-md:z-20 max-md:transition-transform max-md:duration-300 max-md:ease-soft',
          !showDetail && 'max-md:invisible max-md:translate-y-full',
        )}
      >
        {mode === 'import' && <ImportForm aiEnabled={data.ai.enabled} onCancel={closePanel} onDone={showImported} />}
        {mode === 'criteria' && (
          <CriteriaForm
            settings={data.settings}
            cities={data.cities}
            onCancel={closePanel}
            onSaved={async () => {
              await refresh();
              setMode('view');
              setUi({ districts: [], source: '' });
            }}
          />
        )}
        {mode === 'prefs' && <Preferences count={items.length} onChanged={afterChange} onCancel={closePanel} />}
        {mode === 'view' && (
          <Detail
            item={selected}
            budget={data.settings.budget}
            query={ui.q}
            onMark={mark}
            onBack={() => setUi({ sel: null })}
            onSelect={select}
          />
        )}
      </section>
    </div>
  );
}
