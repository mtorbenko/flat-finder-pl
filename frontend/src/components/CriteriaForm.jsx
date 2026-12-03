import { useState } from 'react';
import {
  Actions,
  Button,
  Check,
  Field,
  Form,
  Group,
  Input,
  Lead,
  Message,
  Panel,
  PanelBar,
  PanelTitle,
  Select,
} from './ui.jsx';
import { post } from '../api.js';
import { SOURCES } from '../text.js';

const toggle = (list, value) => (list.includes(value) ? list.filter(x => x !== value) : [...list, value]);

/* Room count as a row of toggles: the checkbox is hidden, its label is the button. */
const RoomToggle = ({ label, ...props }) => (
  <label className="flex h-[34px] min-w-11 cursor-pointer items-center justify-center rounded-lg border border-line-strong bg-panel px-3 font-mono text-ink has-checked:border-ink has-checked:bg-ink has-checked:text-bg has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent">
    <input type="checkbox" className="sr-only" {...props} />
    {label}
  </label>
);

export default function CriteriaForm({ settings, cities, onSaved, onCancel }) {
  const [form, setForm] = useState(settings);
  const [message, setMessage] = useState(null);
  const city = cities.find(c => c.id === form.city);
  const set = patch => setForm(current => ({ ...current, ...patch }));
  const number = name => ({
    name,
    type: 'number',
    inputMode: 'numeric',
    required: true,
    value: form[name],
    onChange: e => set({ [name]: e.target.value }),
  });

  async function save(body) {
    setMessage({ text: 'Зберігаю' });
    try {
      await post('/api/settings', body);
      onSaved();
    } catch (error) {
      setMessage({ text: error.message, error: true });
    }
  }
  const submit = event => {
    event.preventDefault();
    save(form);
  };

  return (
    <Panel>
      <PanelBar onBack={onCancel}>
        <span className="text-[13px] text-ink-2">Критерії пошуку</span>
      </PanelBar>
      <PanelTitle>Що шукаємо</PanelTitle>
      <Lead>
        Збережені оголошення переоцінюються одразу. Якщо змінити місто, бюджет, площу, кімнати, сайти або райони, пошук
        на сайтах запуститься заново з новими фільтрами
      </Lead>
      <Form onSubmit={submit}>
        <Field label="Місто">
          <Select value={form.city} onChange={e => set({ city: e.target.value, districts: [] })}>
            {cities.map(c => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </Select>
        </Field>
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="Бюджет на місяць за все, zł">
            <Input {...number('budget')} min="100" step="50" />
          </Field>
          <Field label="Мінімальна площа, м²">
            <Input {...number('min_area')} min="0" step="1" />
          </Field>
          <Field label="Мешканців">
            <Input {...number('people')} min="1" max="10" step="1" />
          </Field>
        </div>
        <Group legend="Кімнати">
          <div className="flex flex-wrap gap-1">
            {[1, 2, 3, 4].map(n => (
              <RoomToggle
                key={n}
                label={n === 4 ? '4+' : n}
                checked={form.rooms.includes(n)}
                onChange={() => set({ rooms: toggle(form.rooms, n).sort() })}
              />
            ))}
          </div>
        </Group>
        <Group legend="Обов’язково">
          <Check
            label="Посудомийка"
            checked={form.require_dishwasher}
            onChange={e => set({ require_dishwasher: e.target.checked })}
          />
          <Check
            label="Ванна"
            checked={form.require_bathtub}
            onChange={e => set({ require_bathtub: e.target.checked })}
          />
        </Group>
        <Group legend="Сайти">
          {city.sources.map(id => (
            <Check
              key={id}
              label={SOURCES[id]}
              checked={form.sources.includes(id)}
              onChange={() => set({ sources: toggle(form.sources, id) })}
            />
          ))}
        </Group>
        {city.districts.length > 0 && (
          <Group legend={`Райони: ${city.name}`}>
            <p className="text-xs text-ink-3">
              Нічого не вибрано — шукаємо по всьому місту. Райони з позначкою «окремий пошук» фільтруються прямо на OLX
              та Otodom, решта визначається з тексту оголошення
            </p>
            <div className="grid grid-cols-[repeat(auto-fill,minmax(190px,1fr))] gap-x-3 gap-y-0.5">
              {city.districts.map(d => (
                <Check
                  key={d.name}
                  label={d.name}
                  hint={d.own_search ? 'окремий пошук' : null}
                  checked={form.districts.includes(d.name)}
                  onChange={() => set({ districts: toggle(form.districts, d.name) })}
                />
              ))}
            </div>
          </Group>
        )}
        <Actions>
          <Button variant="primary" type="submit">
            Зберегти
          </Button>
          <Button variant="ghost" onClick={onCancel}>
            Скасувати
          </Button>
          <Button variant="ghost" onClick={() => save({ reset: true })}>
            Як спочатку
          </Button>
          <Message message={message} />
        </Actions>
      </Form>
    </Panel>
  );
}
