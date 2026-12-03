"""`flat-finder`: start the local server and open the interface. Searching starts from its button."""

import json
import threading
import webbrowser
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from . import app, paths
from .store import db, legacy


def already_running(url):
    try:
        with urlopen(url + '/api/ping', timeout=2) as response:
            return json.loads(response.read()).get('app') == 'flat-finder-pl'
    except (URLError, OSError, ValueError):
        return False


def main():
    import uvicorn

    from .api.server import api

    url = f'http://127.0.0.1:{paths.PORT}'
    if already_running(url):
        print(f'Програма вже запущена: {url}', flush=True)
        webbrowser.open(url)
        return
    if not db.exists() and legacy.looks_legacy(Path.cwd()):
        print(f'Переношу дані попередньої версії: {legacy.import_from(Path.cwd())} оголошень', flush=True)
    db.kv_set('search', {**(db.kv_get('search') or {}), 'running': False})
    print(f'Інтерфейс: {url}\nДані: {paths.ROOT}\nПошук запускається кнопкою на сайті. Ctrl+C — зупинка.', flush=True)
    threading.Timer(1.0, webbrowser.open, [url]).start()
    try:
        uvicorn.run(api, host='127.0.0.1', port=paths.PORT, log_level='warning')
    except OSError:
        raise SystemExit(f'Порт {paths.PORT} зайнятий іншою програмою. Закрий її та запусти ще раз.') from None
    finally:
        app.stop_search(wait=8)


if __name__ == '__main__':
    main()
