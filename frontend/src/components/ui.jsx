/* Small building blocks used on every screen. Change a button or a field here and it changes everywhere. */
import clsx from 'clsx';
import { ArrowLeft } from 'lucide-react';

export const ICON = { size: 16, strokeWidth: 1.5, 'aria-hidden': true, className: 'flex-none' };

const BUTTON =
  'inline-flex items-center justify-center gap-2 rounded-lg border font-medium whitespace-nowrap no-underline cursor-pointer ' +
  'transition-[background-color,transform,opacity] duration-150 ease-soft active:scale-[.98] disabled:opacity-50 disabled:cursor-default disabled:active:scale-100';
const VARIANT = {
  default: 'border-line-strong bg-panel text-ink hover:bg-raised',
  primary: 'border-ink bg-ink text-bg hover:opacity-90',
  ghost: 'border-transparent bg-transparent text-ink-2 hover:bg-raised hover:text-ink',
  danger: 'border-bad bg-transparent text-bad hover:bg-raised',
};
const SIZE = { md: 'h-[34px] px-3.5', sm: 'h-7 px-2.5 text-[13px]', icon: 'h-[34px] w-[34px]', 'icon-sm': 'h-7 w-7' };

export function Button({ variant = 'default', size = 'md', className, href, ...props }) {
  const classes = clsx(BUTTON, VARIANT[variant], SIZE[size], className);
  return href ? (
    <a className={classes} href={href} {...props} />
  ) : (
    <button type="button" className={classes} {...props} />
  );
}

const DOT = {
  candidate: 'bg-ok',
  review: 'bg-warn',
  excluded: 'bg-bad',
  muted: 'bg-ink-3',
  fav: 'bg-transparent shadow-[inset_0_0_0_1.5px_var(--seg3)]',
};
export const Dot = ({ kind = 'muted', className, ...props }) => (
  <span className={clsx('size-2 flex-none rounded-full', DOT[kind], className)} {...props} />
);

export const Num = ({ children, className }) => (
  <span className={clsx('font-mono tabular-nums', className)}>{children}</span>
);

/* ---------- form pieces ---------- */
export const CONTROL =
  'min-h-9 rounded-lg border border-line-strong bg-panel px-2.5 py-2 text-ink focus:border-accent focus:outline-none';

export const Field = ({ label, children, className }) => (
  <label className={clsx('flex flex-col gap-1.5 text-[13px] text-ink-2', className)}>
    {label}
    {children}
  </label>
);
export const Input = ({ className, ...props }) => <input className={clsx(CONTROL, className)} {...props} />;
export const Select = ({ className, ...props }) => <select className={clsx(CONTROL, className)} {...props} />;
export const Textarea = ({ className, ...props }) => (
  <textarea className={clsx(CONTROL, 'resize-y leading-5', className)} {...props} />
);

export const Check = ({ label, hint, className, ...props }) => (
  <label className={clsx('flex min-h-8 cursor-pointer items-center gap-2.5 text-ink', className)}>
    <input type="checkbox" className="size-3.5" {...props} />
    <span>
      {label}
      {hint && <span className="text-xs text-ink-3"> {hint}</span>}
    </span>
  </label>
);

export const Group = ({ legend, children }) => (
  <fieldset className="flex flex-col gap-2">
    <legend className="mb-1.5 text-[13px] text-ink-2">{legend}</legend>
    {children}
  </fieldset>
);

export const Message = ({ message }) =>
  message ? (
    <span role="status" className={clsx('text-[13px]', message.error && 'text-bad')}>
      {message.text}
    </span>
  ) : null;

/* ---------- the right-hand panel ---------- */
export const Panel = ({ children }) => (
  <div className="max-w-[760px] px-4 pt-4 pb-10 md:px-6 md:pt-5 lg:px-8 lg:pt-6 lg:pb-12">{children}</div>
);

export function PanelBar({ onBack, backLabel = 'Назад', children }) {
  return (
    <div className="mb-5 flex items-center gap-2">
      <Button variant="ghost" size="icon" className="md:hidden" onClick={onBack} aria-label={backLabel}>
        <ArrowLeft {...ICON} />
      </Button>
      {children}
    </div>
  );
}

export const PanelTitle = ({ children }) => (
  <h2 className="mt-3 mb-2 text-xl leading-[26px] font-medium tracking-[-.01em] text-balance [overflow-wrap:anywhere] md:text-2xl md:leading-[30px]">
    {children}
  </h2>
);
export const Lead = ({ children, className }) => <p className={clsx('text-ink-2', className)}>{children}</p>;

export const Section = ({ title, children }) => (
  <section className="mt-8">
    <h3 className="mb-3 text-[13px] font-medium text-ink-3">{title}</h3>
    {children}
  </section>
);

export const Form = ({ className, ...props }) => (
  <form className={clsx('mt-6 flex flex-col gap-4', className)} {...props} />
);
export const Actions = ({ children }) => <div className="flex flex-wrap items-center gap-2">{children}</div>;
