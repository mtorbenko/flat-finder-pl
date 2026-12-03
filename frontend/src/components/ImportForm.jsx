import { useState } from 'react';
import { Actions, Button, Field, Form, Input, Lead, Message, Panel, PanelBar, PanelTitle, Textarea } from './ui.jsx';
import { post } from '../api.js';

export default function ImportForm({ aiEnabled, onDone, onCancel }) {
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setMessage({ text: 'Розбираю опис' });
    try {
      const { key } = await post('/api/import', Object.fromEntries(new FormData(event.target)));
      onDone(key);
    } catch (error) {
      setMessage({ text: error.message, error: true });
    } finally {
      setBusy(false);
    }
  }
  return (
    <Panel>
      <PanelBar onBack={onCancel}>
        <span className="text-[13px] text-ink-2">Нове оголошення</span>
      </PanelBar>
      <PanelTitle>Додати з іншого сайту</PanelTitle>
      <Lead>Опис розбирає той самий парсер{aiEnabled ? ' і AI' : ''}. Платіж без суми не рахується як нуль</Lead>
      <Form onSubmit={submit}>
        <Field label="Посилання">
          <Input name="url" type="url" placeholder="https://" autoFocus />
        </Field>
        <div className="grid gap-3 md:grid-cols-[1fr_140px]">
          <Field label="Назва, район, площа, кімнати">
            <Input name="title" required placeholder="Jasień, 32 m², 1 pokój" />
          </Field>
          <Field label="Оренда, zł">
            <Input name="rent" type="number" min="0" step="0.01" inputMode="decimal" />
          </Field>
        </div>
        <Field label="Повний опис польською">
          <Textarea
            name="description"
            required
            className="min-h-[200px]"
            placeholder="Встав опис разом із платежами й обладнанням"
          />
        </Field>
        <Actions>
          <Button variant="primary" type="submit" disabled={busy}>
            Перевірити й додати
          </Button>
          <Button variant="ghost" onClick={onCancel}>
            Скасувати
          </Button>
          <Message message={message} />
        </Actions>
      </Form>
    </Panel>
  );
}
