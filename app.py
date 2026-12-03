"""MindGrid AI V5: website desktop shell with integrated V4 worker."""
import re
import threading
import time
import webbrowser
from collections import deque

import keyring
import webview
import worker

SITE = 'https://mindgridai-official.github.io/MindGrid-AI/'
KEY_SERVICE = 'MindGrid AI Worker'
KEY_ACCOUNT = 'default'
KEY_PATTERN = re.compile(r'^mg_[a-f0-9]{64}$')

class Controller:
    def __init__(self):
        self.stop_event = threading.Event()
        self.thread = None
        self.lock = threading.Lock()
        self.state = 'offline'
        self.detail = 'Не запущен'
        self.jobs = 0
        self.logs = deque(maxlen=80)

    def log(self, message):
        message = str(message)
        with self.lock:
            if message.startswith('Online. Waiting'):
                self.state, self.detail = 'online', 'Подключено. Ожидание заданий'
            elif message.startswith('Registration successful'):
                self.state, self.detail = 'online', 'Подключено к сети'
            elif message.startswith('Result accepted'):
                self.jobs += 1
                self.state, self.detail = 'online', 'Задание выполнено'
            elif message.startswith('Worker error') or message.startswith('Connection error'):
                self.state, self.detail = 'error', message[:150]
            if not (message.startswith('Online. Waiting') and self.logs and self.logs[-1] == message):
                self.logs.append(message)

    def status(self):
        with self.lock:
            return {'state': self.state, 'detail': self.detail,
                    'jobs_session': self.jobs, 'logs': list(self.logs)[-15:],
                    'key_saved': bool(keyring.get_password(KEY_SERVICE, KEY_ACCOUNT))}

    def start(self):
        if self.thread and self.thread.is_alive():
            return {'ok': True, 'message': 'Уже запущен'}
        key = keyring.get_password(KEY_SERVICE, KEY_ACCOUNT)
        if not key or not KEY_PATTERN.fullmatch(key):
            return {'ok': False, 'message': 'Сначала сохраните ключ участника'}
        self.stop_event.clear()
        with self.lock:
            self.state, self.detail = 'connecting', 'Подключение…'
        def run():
            try:
                worker.main(worker_key=key, stop_event=self.stop_event, log=self.log)
            except Exception as exc:
                self.log('Connection error: ' + str(exc))
            finally:
                with self.lock:
                    self.state = 'offline'
                    self.detail = 'Остановлен'
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        return {'ok': True, 'message': 'Подключаемся…'}

    def stop(self):
        self.stop_event.set()
        with self.lock:
            self.detail = 'Останавливается после текущего запроса…'
        return {'ok': True}

    def configure_key(self):
        # Native dialog: never display or send a stored secret to the website.
        def dialog():
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.title('MindGrid AI — Ключ участника')
            root.geometry('520x205')
            root.resizable(False, False)
            root.attributes('-topmost', True)
            tk.Label(root, text='Введите Worker Key, созданный в личном кабинете:', wraplength=480).pack(pady=(16, 8))
            value = tk.StringVar()
            entry = tk.Entry(root, textvariable=value, show='*', width=68)
            entry.pack(padx=16, fill='x')
            entry.focus_set()
            def save():
                key = value.get().strip()
                if not KEY_PATTERN.fullmatch(key):
                    messagebox.showerror('MindGrid AI', 'Неверный формат ключа', parent=root)
                    return
                if self.thread and self.thread.is_alive():
                    messagebox.showinfo('MindGrid AI', 'Сначала остановите вычисления', parent=root)
                    return
                keyring.set_password(KEY_SERVICE, KEY_ACCOUNT, key)
                value.set('')
                root.destroy()
                self.start()
            tk.Button(root, text='Сохранить и подключиться', command=save).pack(pady=15)
            root.mainloop()
        threading.Thread(target=dialog, daemon=True).start()
        return {'ok': True, 'message': 'Открыто окно для ключа'}

    def open_browser(self):
        webbrowser.open(SITE)
        return {'ok': True}

controller = Controller()

# Desktop controls are added to the existing public website, not a replacement website.
OVERLAY = r'''
(() => {
  if (document.getElementById('mg-v5-panel')) return;
  const css = document.createElement('style');
  css.textContent = `#mg-v5-panel{position:fixed;z-index:2147483647;right:18px;bottom:18px;width:min(330px,calc(100vw - 36px));background:#111b37;color:#edf5ff;border:1px solid #5268b4;border-radius:17px;box-shadow:0 12px 50px #0009;font:14px system-ui;padding:15px}#mg-v5-panel button{background:#334b85;color:#fff;border:0;border-radius:8px;padding:9px 11px;margin:4px;cursor:pointer}#mg-v5-panel button.primary{background:linear-gradient(90deg,#087fe0,#8544e8)}#mg-v5-panel .dot{display:inline-block;width:10px;height:10px;border-radius:50%;background:#e35e70;margin-right:6px}#mg-v5-panel .dot.online{background:#3bd9a3}#mg-v5-panel .dot.connecting{background:#ffce5a}#mg-v5-panel details{margin-top:7px}#mg-v5-panel pre{font:11px monospace;max-height:105px;overflow:auto;white-space:pre-wrap;color:#a9b9d9}#mg-v5-panel #mg-msg{font-size:12px;color:#b8c8e8}`;
  document.head.appendChild(css);
  const el=document.createElement('aside');el.id='mg-v5-panel';
  el.innerHTML=`<div style="font-weight:800;font-size:17px;margin-bottom:9px">⚡ MindGrid AI Worker</div><div><span id="mg-dot" class="dot"></span><b id="mg-state">Проверка…</b></div><div id="mg-detail" style="color:#aebcdb;font-size:12px;margin:6px 0">Подключение</div><div><button class="primary" id="mg-start">▶ Запустить</button><button id="mg-stop">■ Остановить</button><button id="mg-key">🔑 Ключ</button></div><div id="mg-msg"></div><details><summary style="cursor:pointer">Технический журнал</summary><pre id="mg-log"></pre></details>`;
  document.body.appendChild(el);
  async function api(name){try{const fn=window.pywebview?.api?.[name];if(!fn)return null;return await fn()}catch(e){document.getElementById('mg-msg').textContent=String(e);return null}}
  for(const [id,name] of [['mg-start','start'],['mg-stop','stop'],['mg-key','configure_key']])document.getElementById(id).onclick=async()=>{const r=await api(name);if(r?.message)document.getElementById('mg-msg').textContent=r.message;refresh()};
  async function refresh(){const s=await api('status');if(!s)return;document.getElementById('mg-dot').className='dot '+s.state;document.getElementById('mg-state').textContent=({online:'Online',connecting:'Подключение',offline:'Offline',error:'Ошибка'})[s.state]||s.state;document.getElementById('mg-detail').textContent=s.detail+' · Выполнено в сеансе: '+s.jobs_session;document.getElementById('mg-log').textContent=s.logs.join('\n');}
  refresh();setInterval(refresh,4000);
})();
'''

def main():
    window = webview.create_window('MindGrid AI — Together We Compute', SITE, width=1240, height=820, min_size=(750, 540), js_api=controller, background_color='#070c20')
    def loaded():
        try:
            window.evaluate_js(OVERLAY)
        except Exception as exc:
            print('UI injection error:', exc)
    window.events.loaded += loaded
    def startup():
        if keyring.get_password(KEY_SERVICE, KEY_ACCOUNT):
            controller.start()
    webview.start(startup, gui='edgechromium', debug=False)
    controller.stop_event.set()

if __name__ == '__main__':
    main()
