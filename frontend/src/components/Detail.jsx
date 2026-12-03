import { useEffect, useState } from 'react';
import clsx from 'clsx';
import { ExternalLink, Star, X } from 'lucide-react';
import { perMeter } from './Meter.jsx';
import Receipt from './Receipt.jsx';
import { Button, CONTROL, Dot, ICON, Num, Panel, PanelBar, PanelTitle, Section } from './ui.jsx';
import { CATEGORY, CONTACTS, SOURCES, noteText, plain } from '../text.js';

function Highlight({ text, query }) {
  const q = query.trim();
  if (!q) return text;
  const parts = String(text).split(new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi'));
  return parts.map((part, i) => (i % 2 ? <mark key={i}>{part}</mark> : part));
}

const FACT_TONE = {
  yes: 'font-medium text-ok',
  no: 'font-medium text-bad',
  unknown: 'text-ink-2',
  plain: 'font-medium font-mono tabular-nums',
};
const Fact = ({ label, value, tone = 'plain' }) => (
  <div className="rounded-[10px] border border-line bg-panel px-3 py-2.5">
    <span className="block text-xs text-ink-3">{label}</span>
    <span className={FACT_TONE[tone]}>{value}</span>
  </div>
);
const yesNo = v => (v === true ? ['Є', 'yes'] : v === false ? ['Немає', 'no'] : ['Не згадано', 'unknown']);

const Issues = ({ items, kind, muted }) => (
  <ul className="flex flex-col gap-2">
    {items.map((n, i) => (
      <li key={i} className={clsx('flex items-start gap-2.5', muted && 'text-ink-2')}>
        <Dot kind={kind} className="mt-1.5" />
        {noteText(n)}
      </li>
    ))}
  </ul>
);

/* Notes are saved when the field loses focus, so typing does not send a request per letter. */
function Notes({ item, onMark }) {
  const [text, setText] = useState(item.note);
  useEffect(() => setText(item.note), [item.key, item.note]);
  return (
    <div className="flex flex-col gap-2">
      <select
        aria-label="Статус контакту"
        className={CONTROL}
        value={item.contact}
        onChange={e => onMark({ contact: e.target.value })}
      >
        {Object.entries(CONTACTS).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      <textarea
        aria-label="Нотатка"
        className={clsx(CONTROL, 'min-h-[72px] resize-y leading-5')}
        placeholder="Нотатка: що сказав власник, коли перегляд"
        value={text}
        onChange={e => setText(e.target.value)}
        onBlur={() => text !== item.note && onMark({ note: text })}
      />
    </div>
  );
}

export default function Detail({ item, budget, query, onMark, onBack, onSelect }) {
  if (!item)
    return (
      <div className="flex h-full items-center justify-center p-8 text-center text-ink-2">
        Вибери оголошення зі списку
      </div>
    );
  const ppm = perMeter(item);
  const [dish, dishTone] = yesNo(item.dishwasher);
  const [bath, bathTone] = yesNo(item.bathtub ? true : null);
  const failedCriteria = item.category === 'excluded' && !item.rejected;
  return (
    <Panel>
      <PanelBar onBack={onBack} backLabel="До списку">
        <span className="inline-flex items-center gap-2 text-[13px] text-ink-2">
          <Dot kind={item.category} />
          {CATEGORY[item.category]}
        </span>
        <span className="flex-1" />
        {!item.rejected && (
          <Button
            variant="ghost"
            size="icon"
            aria-pressed={item.fav}
            title={`${item.fav ? 'Прибрати з обраного' : 'В обране'} (f)`}
            aria-label={item.fav ? 'Прибрати з обраного' : 'В обране'}
            onClick={() => onMark({ fav: !item.fav })}
          >
            <Star {...ICON} className={clsx('flex-none', item.fav && 'fill-extra stroke-extra')} />
          </Button>
        )}
        {item.rejected && (
          <Button title="Повернути (h)" onClick={() => onMark({ rejected: false })}>
            Повернути
          </Button>
        )}
        {!item.rejected && !failedCriteria && (
          <Button
            variant="ghost"
            size="icon"
            title="Відхилити (h)"
            aria-label="Відхилити"
            onClick={() => onMark({ rejected: true })}
          >
            <X {...ICON} />
          </Button>
        )}
        {item.url && (
          <Button href={item.url} target="_blank" rel="noopener noreferrer">
            Оголошення <ExternalLink {...ICON} />
          </Button>
        )}
      </PanelBar>
      <PanelTitle>
        <Highlight text={item.title} query={query} />
      </PanelTitle>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-ink-2">
        <span>{item.district || 'Район не визначено'}</span>
        <span>
          <Num>{item.area ?? '?'}</Num> м²
        </span>
        <span>{item.rooms ?? '?'} кімн.</span>
        {ppm && (
          <span>
            <Num>{plain(ppm)}</Num> zł за м²
          </span>
        )}
        <span>{SOURCES[item.source] || item.source}</span>
      </div>

      <Section title="Щомісяця">
        <Receipt item={item} budget={budget} />
      </Section>

      {item.reasons.length > 0 && (
        <Section title="Що не так">
          <Issues items={item.reasons} kind={item.category === 'excluded' ? 'excluded' : 'review'} />
        </Section>
      )}

      <Section title="Квартира">
        <div className="grid grid-cols-[repeat(auto-fit,minmax(120px,1fr))] gap-2">
          <Fact label="Посудомийка" value={dish} tone={dishTone} />
          <Fact label="Ванна" value={bath} tone={bathTone} />
          <Fact label="Площа" value={`${item.area ?? '—'} м²`} />
          <Fact label="Кімнати" value={item.rooms ?? '—'} />
        </div>
      </Section>

      {(item.ai_summary || item.fee_evidence) && (
        <Section title={item.ai_used ? 'Розбір AI' : 'Звідки сума'}>
          <div className="rounded-[10px] bg-accent-soft px-3.5 py-3">
            {item.ai_summary && <p>{item.ai_summary}</p>}
            {item.fee_evidence && (
              <q className={clsx('block text-[13px] text-ink-2', item.ai_summary && 'mt-2')}>{item.fee_evidence}</q>
            )}
          </div>
        </Section>
      )}

      {item.warnings.length > 0 && (
        <Section title="Уточнити у власника">
          <Issues items={item.warnings} muted />
        </Section>
      )}

      {item.same_as && (
        <Section title="Схожі оголошення">
          <ul className="flex flex-col gap-1">
            {item.same_as.map(other => (
              <li key={other.key}>
                <button
                  type="button"
                  className="cursor-pointer text-left text-accent underline underline-offset-[3px]"
                  onClick={() => onSelect(other.key)}
                >
                  {other.title}
                </button>{' '}
                <span className="text-[13px] text-ink-3">{SOURCES[other.source] || other.source}</span>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="Мої нотатки">
        <Notes item={item} onMark={onMark} />
      </Section>

      <Section title="Опис">
        <div className="max-w-[68ch] leading-[22px] whitespace-pre-wrap text-ink-2">
          <Highlight text={item.description} query={query} />
        </div>
      </Section>
      <p className="mt-8 text-xs text-ink-3">
        Вперше знайдено <Num>{item.first_seen}</Num> · востаннє <Num>{item.last_seen}</Num>
      </p>
    </Panel>
  );
}
