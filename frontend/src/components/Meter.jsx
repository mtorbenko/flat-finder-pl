import clsx from 'clsx';
import { zl } from '../text.js';

export const pricePrefix = x => (x.total == null ? '' : x.approximate ? '≈ ' : x.exact ? '' : 'від ');
export const perMeter = x => (x.total != null && x.area ? x.total / x.area : null);

const known = item =>
  item.total ??
  (item.rent == null ? 0 : item.rent + (item.admin || 0) + (item.extras || []).reduce((sum, e) => sum + e.amount, 0));

/* Where the limit sits on the bar, 0..1. The bar ends at the limit; it only grows past it when the cost does. */
export const limitShare = (item, budget) => budget / Math.max(budget, known(item));
const tickLeft = share => `min(${(share * 100).toFixed(2)}%, calc(100% - 1.5px))`;

/* The project's signature: monthly cost against the limit, with a tick at the limit. */
export default function Meter({ item, budget, large = false, className }) {
  const track = clsx('relative flex bg-raised', large ? 'h-2.5 rounded-[5px]' : 'h-1.5 rounded-[3px]', className);
  const tick = clsx('absolute w-[1.5px] rounded-[1px] bg-ink', large ? '-inset-y-[5px]' : '-inset-y-[3px]');
  if (item.rent == null) {
    return (
      <div className={track} aria-hidden="true">
        <span className={tick} style={{ left: tickLeft(1) }} />
      </div>
    );
  }
  const admin = item.admin || 0;
  const extra = (item.extras || []).reduce((sum, e) => sum + e.amount, 0);
  const total = known(item);
  const scale = Math.max(budget, total);
  const pct = v => `${((Math.max(0, v) / scale) * 100).toFixed(2)}%`;
  const rent = Math.min(item.rent, budget);
  const fee = Math.min(admin, budget - rent);
  const more = Math.min(extra, budget - rent - fee);
  const over = Math.max(0, total - budget);
  const label = large ? { role: 'img', 'aria-label': `${zl(total)} з ліміту ${zl(budget)}` } : { 'aria-hidden': true };
  return (
    <div className={track} {...label}>
      <i className="block h-full rounded-l-[3px] bg-rent" style={{ width: pct(rent) }} />
      <i className="block h-full bg-fee" style={{ width: pct(fee) }} />
      <i className="block h-full bg-extra" style={{ width: pct(more) }} />
      {over > 0 && <i className="block h-full bg-bad" style={{ width: pct(over) }} />}
      <span className={tick} style={{ left: tickLeft(limitShare(item, budget)) }} />
    </div>
  );
}
