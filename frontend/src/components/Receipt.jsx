import clsx from 'clsx';
import Meter, { limitShare, pricePrefix } from './Meter.jsx';
import { costLabel, zl } from '../text.js';

const Swatch = ({ className, style }) => (
  <span className={clsx('mr-2.5 inline-block size-2 rounded-[2px] align-[1px]', className)} style={style} />
);

function Line({ swatch, label, value, tone, total }) {
  return (
    <tr className={clsx(tone === 'muted' && 'text-ink-2', total && 'font-medium')}>
      <td className={clsx('py-1.5 align-baseline', total && 'border-t border-dashed border-line-strong pt-3')}>
        {swatch}
        {label}
      </td>
      <td
        className={clsx(
          'py-1.5 pl-4 text-right align-baseline font-mono whitespace-nowrap tabular-nums',
          total && 'border-t border-dashed border-line-strong pt-3 text-[22px] leading-7',
          tone === 'bad' && 'text-bad',
        )}
      >
        {value}
      </td>
    </tr>
  );
}

/* One-off and optional payments sit under the limit: they are real money, but not part of the monthly sum. */
const Aside = ({ label, value }) => (
  <div className="mt-3 flex justify-between border-t border-line pt-3 text-[13px] text-ink-2">
    <span>{label}</span>
    <span className="font-mono tabular-nums">{value}</span>
  </div>
);

export default function Receipt({ item, budget }) {
  const { admin, total } = item;
  const seasonal = Object.entries(item.seasonal_totals || {});
  const over = total != null && total > budget;
  const adminLabel = `Адмінплатіж${item.approximate ? ', приблизно' : ''}${seasonal.length ? ', дорожчий сезон' : ''}`;
  return (
    <div className="rounded-[14px] border border-line bg-sunk p-5">
      <table className="w-full border-collapse">
        <tbody>
          <Line swatch={<Swatch className="bg-rent" />} label="Оренда власнику" value={zl(item.rent)} />
          <Line
            swatch={<Swatch className="bg-fee" />}
            label={adminLabel}
            tone={admin == null ? 'muted' : undefined}
            value={admin == null ? 'не вказано' : `${item.approximate ? '≈ ' : ''}${zl(admin)}`}
          />
          {(item.extras || []).map((e, i) => (
            <Line
              key={`e${i}`}
              swatch={<Swatch className="bg-extra" />}
              label={costLabel(e.label)}
              value={zl(e.amount)}
            />
          ))}
          {(item.unknown_utilities || []).map((u, i) => (
            <Line
              key={`u${i}`}
              swatch={<Swatch style={{ boxShadow: 'inset 0 0 0 1px var(--bad)' }} />}
              label={costLabel(u)}
              value="сума невідома"
              tone="bad"
            />
          ))}
          <Line
            total
            label={`Разом${item.exact ? '' : ', відомі платежі'}`}
            value={`${pricePrefix(item)}${zl(total)}`}
          />
          {seasonal.map(([season, value]) => (
            <Line
              key={season}
              tone="muted"
              label={season === 'summer' ? 'Влітку' : 'Взимку'}
              value={`від ${zl(value)}`}
            />
          ))}
        </tbody>
      </table>
      <Meter item={item} budget={budget} large className="mt-4 mb-2" />
      {/* The label ends exactly under the tick, wherever the tick is. */}
      <div className="relative h-4 font-mono text-xs text-ink-3">
        <span>0</span>
        <span
          className="absolute top-0 whitespace-nowrap"
          style={{ right: `${((1 - limitShare(item, budget)) * 100).toFixed(2)}%` }}
        >
          ліміт {zl(budget)}
        </span>
      </div>
      <p className={clsx('mt-3 text-[13px]', total != null && (over ? 'text-bad' : 'text-ok'))}>
        {total == null
          ? 'Оренда невідома, суму не порахувати'
          : over
            ? `На ${zl(total - budget)} більше за ліміт`
            : `Запас ${zl(budget - total)}${item.exact ? '' : ', без невідомих доплат'}`}
      </p>
      <Aside label="Застава, платиться один раз" value={item.deposit == null ? 'не вказано' : zl(item.deposit)} />
      {(item.optional_costs || []).map((c, i) => (
        <Aside key={i} label={`${costLabel(c.label)}, за бажанням`} value={zl(c.amount)} />
      ))}
    </div>
  );
}
