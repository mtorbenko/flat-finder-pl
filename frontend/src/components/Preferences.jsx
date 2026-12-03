import { useEffect, useState } from 'react';
import {
  Actions,
  Button,
  Field,
  Form,
  Input,
  Lead,
  Message,
  Panel,
  PanelBar,
  PanelTitle,
  Section,
  Select,
} from './ui.jsx';
import { get, post } from '../api.js';

const Link = ({ href, children }) => (
  <a className="text-[13px]" href={href} target="_blank" rel="noopener noreferrer">
    {children}
  </a>
);

function AiSettings({ onChanged }) {
  const [config, setConfig] = useState(null);
  const [provider, setProvider] = useState('off');
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = fresh => {
    setConfig(fresh);
    setProvider(fresh.provider);
  };
  useEffect(() => {
    get('/api/ai')
      .then(load)
      .catch(error => setMessage({ text: error.message, error: true }));
  }, []);
  if (!config) return <Lead>{message ? message.text : 'Завантаження'}</Lead>;
  const chosen = config.providers.find(p => p.id === provider);

  async function run(action, done) {
    setBusy(true);
    try {
      load(await action());
      setMessage({ text: done });
      onChanged();
    } catch (error) {
      setMessage({ text: error.message, error: true });
    } finally {
      setBusy(false);
    }
  }
  function submit(event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.target));
    setMessage({ text: provider === 'off' ? 'Зберігаю' : 'Перевіряю' });
    run(() => post('/api/ai', body), provider === 'off' ? 'AI вимкнено' : 'Працює, збережено');
  }
  return (
    <Form onSubmit={submit}>
      <Field label="Провайдер">
        <Select
          name="provider"
          value={provider}
          onChange={e => {
            setProvider(e.target.value);
            setMessage(null);
          }}
        >
          {config.providers.map(p => (
            <option key={p.id} value={p.id}>
              {p.label}
            </option>
          ))}
          <option value="off">Без AI</option>
          {config.provider === 'custom' && <option value="custom">Власний API (файл .env)</option>}
        </Select>
      </Field>
      {chosen && chosen.needs_key && (
        <>
          <Field label="Ключ API">
            <Input
              key={chosen.id}
              name="key"
              type="password"
              autoComplete="off"
              spellCheck="false"
              placeholder={
                chosen.key_hint ? `Збережено ••••${chosen.key_hint}. Залиш порожнім, щоб не міняти` : 'Встав ключ'
              }
            />
          </Field>
          <Link href={chosen.key_url}>Отримати ключ</Link>
        </>
      )}
      {chosen && !chosen.needs_key && (
        <>
          <Field label="Модель Ollama">
            <Input
              key={chosen.id}
              name="model"
              autoComplete="off"
              spellCheck="false"
              defaultValue={config.provider === 'ollama' ? config.model : chosen.model}
            />
          </Field>
          <Link href={chosen.key_url}>Встановити Ollama</Link>
        </>
      )}
      <Actions>
        <Button variant="primary" type="submit" disabled={busy}>
          {chosen ? 'Перевірити й зберегти' : 'Зберегти'}
        </Button>
        {chosen && chosen.key_hint && (
          <Button variant="ghost" onClick={() => run(() => post('/api/ai/delete', { provider }), 'Ключ видалено')}>
            Видалити ключ
          </Button>
        )}
        <Message message={message} />
      </Actions>
    </Form>
  );
}

function ClearListings({ count, onChanged }) {
  const [asking, setAsking] = useState(false);
  const [message, setMessage] = useState(null);
  async function clear() {
    try {
      await post('/api/clear');
      setAsking(false);
      setMessage({ text: 'Оголошення видалено' });
      onChanged();
    } catch (error) {
      setMessage({ text: error.message, error: true });
    }
  }
  return (
    <div className="mt-3 flex flex-col gap-4">
      {asking && (
        <Lead>
          Видалити всі оголошення в усіх містах (тут {count}), обране, відхилені й нотатки? Це не можна скасувати
        </Lead>
      )}
      <Actions>
        {asking ? (
          <>
            <Button variant="danger" onClick={clear}>
              Так, видалити
            </Button>
            <Button variant="ghost" onClick={() => setAsking(false)}>
              Скасувати
            </Button>
          </>
        ) : (
          <Button
            variant="danger"
            onClick={() => {
              setAsking(true);
              setMessage(null);
            }}
          >
            Очистити всі оголошення
          </Button>
        )}
        <Message message={message} />
      </Actions>
    </div>
  );
}

export default function Preferences({ count, onChanged, onCancel }) {
  return (
    <Panel>
      <PanelBar onBack={onCancel}>
        <span className="text-[13px] text-ink-2">Налаштування</span>
      </PanelBar>
      <PanelTitle>Налаштування</PanelTitle>
      <Section title="AI для розбору описів">
        <Lead>
          Ключ зберігається лише на цьому комп’ютері. Описи оголошень надсилаються вибраному провайдеру, крім Ollama
        </Lead>
        <AiSettings onChanged={onChanged} />
      </Section>
      <Section title="Знайдені оголошення">
        <Lead>Критерії, ключ AI, відповіді AI та вхід на сайти лишаються. Нові оголошення з’являться після пошуку</Lead>
        <ClearListings count={count} onChanged={onChanged} />
      </Section>
    </Panel>
  );
}
