import { errorText } from './text.js';

async function request(url, options) {
  let response;
  try {
    response = await fetch(url, { cache: 'no-store', ...options });
  } catch {
    throw new Error('Сервер недоступний. Запусти програму ще раз');
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorText(data.error, data.params));
  return data;
}

export const get = url => request(url);
export const post = (url, body = {}) =>
  request(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
