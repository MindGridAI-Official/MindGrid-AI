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
        self.points_session = 0.0
        self.started_at = None
        self.elapsed_seconds = 0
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
                match = re.search(r'Reward points:\s*([0-9]+(?:\.[0-9]+)?)', message)
                if match:
                    self.points_session += float(match.group(1))
                self.state, self.detail = 'online', 'Задание выполнено'
            elif message.startswith('Worker error') or message.startswith('Connection error'):
                self.state, self.detail = 'error', message[:150]
            if not (message.startswith('Online. Waiting') and self.logs and self.logs[-1] == message):
                self.logs.append(message)

    def status(self):
        with self.lock:
            seconds = self.elapsed_seconds + (max(0, time.monotonic() - self.started_at) if self.started_at is not None else 0)
            return {'state': self.state, 'detail': self.detail,
                    'jobs_session': self.jobs, 'seconds_session': int(seconds), 'points_session': self.points_session, 'earnings': None, 'logs': list(self.logs)[-15:],
                    'key_saved': bool(keyring.get_password(KEY_SERVICE, KEY_ACCOUNT))}

    def start(self):
        if self.thread and self.thread.is_alive():
            return {'ok': True, 'message': 'Уже запущен'}
        key = keyring.get_password(KEY_SERVICE, KEY_ACCOUNT)
        if not key or not KEY_PATTERN.fullmatch(key):
            return {'ok': False, 'message': 'Сначала сохраните ключ участника'}
        self.stop_event.clear()
        with self.lock:
            self.started_at = time.monotonic()
            self.state, self.detail = 'connecting', 'Подключение…'
        def run():
            try:
                worker.main(worker_key=key, stop_event=self.stop_event, log=self.log)
            except Exception as exc:
                self.log('Connection error: ' + str(exc))
            finally:
                with self.lock:
                    if self.started_at is not None:
                        self.elapsed_seconds += max(0, time.monotonic() - self.started_at)
                        self.started_at = None
                    if self.state != 'error':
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
const ID='mindgrid-global-v5';
if(document.getElementById(ID))return;
const words={
ru:['Главная','Вычисления','Майнинг','Кошелёк','DEX','Стейкинг','Сеть','Настройки','Панель участника','Ваша вычислительная станция','Подключено','Подключение','Отключено','Ошибка','Время работы','Выполнено заданий','Баллы за сессию','Подтверждённый доход','Пока нет данных','Запустить вычисления','Остановить','Ключ участника','Журнал работы','Сайт MindGrid','Реальные выплаты появятся после запуска платёжной системы','CPU / GPU — доступны через задания','Квантовые задачи — в разработке','Скрыть панель','Показать панель','Состояние сети','Ожидание заданий','Безопасное подключение','Возможности','В разработке','Текущая сессия'],
en:['Home','Compute','Mining','Wallet','DEX','Staking','Network','Settings','Worker dashboard','Your compute station','Online','Connecting','Offline','Error','Uptime','Completed jobs','Session points','Verified earnings','No data yet','Start computing','Stop','Worker key','Activity log','MindGrid website','Real payouts will appear after the payment system launches','CPU / GPU — available through jobs','Quantum tasks — in development','Hide panel','Show panel','Network status','Waiting for jobs','Secure connection','Capabilities','In development','Current session'],
fr:['Accueil','Calcul','Minage','Portefeuille','DEX','Staking','Réseau','Paramètres','Tableau de bord','Votre station de calcul','En ligne','Connexion','Hors ligne','Erreur','Temps actif','Tâches terminées','Points','Gains vérifiés','Pas de données','Démarrer','Arrêter','Clé Worker','Journal','Site MindGrid','Paiements après lancement du système','CPU / GPU — via tâches','Calcul quantique — en développement','Masquer','Afficher','État du réseau','En attente','Connexion sécurisée','Fonctions','En développement','Session'],
de:['Start','Berechnen','Mining','Wallet','DEX','Staking','Netzwerk','Einstellungen','Worker-Dashboard','Deine Rechenstation','Online','Verbinden','Offline','Fehler','Laufzeit','Aufträge','Punkte','Bestätigte Einnahmen','Keine Daten','Starten','Stoppen','Worker-Schlüssel','Protokoll','MindGrid-Website','Auszahlungen nach Systemstart','CPU / GPU — über Aufträge','Quantenaufgaben — in Entwicklung','Ausblenden','Anzeigen','Netzwerkstatus','Warten auf Aufträge','Sichere Verbindung','Funktionen','In Entwicklung','Sitzung'],
es:['Inicio','Cómputo','Minería','Billetera','DEX','Staking','Red','Ajustes','Panel del trabajador','Tu estación de cómputo','En línea','Conectando','Sin conexión','Error','Tiempo activo','Trabajos','Puntos','Ganancias verificadas','Sin datos','Iniciar','Detener','Clave Worker','Registro','Sitio MindGrid','Pagos tras lanzar el sistema','CPU / GPU — por tareas','Tareas cuánticas — en desarrollo','Ocultar','Mostrar','Estado de red','Esperando tareas','Conexión segura','Funciones','En desarrollo','Sesión'],
it:['Home','Calcolo','Mining','Wallet','DEX','Staking','Rete','Impostazioni','Pannello Worker','La tua stazione','Online','Connessione','Offline','Errore','Tempo attivo','Lavori','Punti','Guadagni verificati','Nessun dato','Avvia','Ferma','Chiave Worker','Registro','Sito MindGrid','Pagamenti dopo il lancio','CPU / GPU — attività','Quantum — in sviluppo','Nascondi','Mostra','Stato rete','In attesa','Connessione sicura','Funzioni','In sviluppo','Sessione'],
pt:['Início','Computação','Mineração','Carteira','DEX','Staking','Rede','Definições','Painel Worker','Sua estação','Online','A ligar','Offline','Erro','Tempo ativo','Tarefas','Pontos','Ganhos verificados','Sem dados','Iniciar','Parar','Chave Worker','Registo','Site MindGrid','Pagamentos após lançamento','CPU / GPU — tarefas','Quantum — em desenvolvimento','Ocultar','Mostrar','Estado da rede','A aguardar','Ligação segura','Funções','Em desenvolvimento','Sessão'],
uk:['Головна','Обчислення','Майнінг','Гаманець','DEX','Стейкінг','Мережа','Налаштування','Панель учасника','Ваша станція','Онлайн','Підключення','Вимкнено','Помилка','Час роботи','Завдання','Бали','Підтверджений дохід','Немає даних','Запустити','Зупинити','Ключ','Журнал','Сайт MindGrid','Виплати після запуску системи','CPU / GPU — через завдання','Квантові задачі — в розробці','Сховати','Показати','Стан мережі','Очікування','Захищене з’єднання','Можливості','У розробці','Сесія'],
pl:['Start','Obliczenia','Mining','Portfel','DEX','Staking','Sieć','Ustawienia','Panel Worker','Twoja stacja','Online','Łączenie','Offline','Błąd','Czas pracy','Zadania','Punkty','Potwierdzone zarobki','Brak danych','Uruchom','Zatrzymaj','Klucz','Dziennik','Strona MindGrid','Wypłaty po uruchomieniu systemu','CPU / GPU — zadania','Quantum — w budowie','Ukryj','Pokaż','Stan sieci','Oczekiwanie','Bezpieczne połączenie','Możliwości','W budowie','Sesja'],
nl:['Home','Berekenen','Mining','Wallet','DEX','Staking','Netwerk','Instellingen','Worker dashboard','Jouw station','Online','Verbinden','Offline','Fout','Actieve tijd','Taken','Punten','Bevestigde inkomsten','Geen gegevens','Start','Stop','Sleutel','Logboek','MindGrid-site','Uitbetalingen na lancering','CPU / GPU — taken','Quantum — in ontwikkeling','Verbergen','Tonen','Netwerkstatus','Wachten','Veilige verbinding','Functies','In ontwikkeling','Sessie'],
tr:['Ana sayfa','Hesaplama','Madencilik','Cüzdan','DEX','Staking','Ağ','Ayarlar','Worker paneli','Hesaplama istasyonunuz','Çevrimiçi','Bağlanıyor','Çevrimdışı','Hata','Çalışma süresi','Görevler','Puanlar','Onaylı kazanç','Veri yok','Başlat','Durdur','Anahtar','Günlük','MindGrid sitesi','Ödemeler sistem açıldığında','CPU / GPU — görevler','Kuantum — geliştirme aşamasında','Gizle','Göster','Ağ durumu','Bekleniyor','Güvenli bağlantı','Özellikler','Geliştirmede','Oturum'],
zh:['首页','计算','挖矿','钱包','DEX','质押','网络','设置','工作节点面板','您的计算工作站','在线','连接中','离线','错误','运行时间','已完成任务','积分','已确认收益','暂无数据','开始计算','停止','工作密钥','运行日志','MindGrid 网站','支付系统上线后显示实际收益','CPU / GPU — 任务','量子任务 — 开发中','隐藏','显示','网络状态','等待任务','安全连接','功能','开发中','当前会话'],
ja:['ホーム','計算','マイニング','ウォレット','DEX','ステーキング','ネットワーク','設定','ワーカーパネル','計算ステーション','オンライン','接続中','オフライン','エラー','稼働時間','完了タスク','ポイント','確定収益','データなし','開始','停止','キー','ログ','MindGridサイト','決済システム開始後に表示','CPU / GPU — タスク','量子タスク — 開発中','隠す','表示','ネットワーク状態','待機中','安全な接続','機能','開発中','セッション'],
ar:['الرئيسية','الحوسبة','التعدين','المحفظة','DEX','التخزين','الشبكة','الإعدادات','لوحة العامل','محطة الحوسبة','متصل','جار الاتصال','غير متصل','خطأ','وقت التشغيل','المهام','النقاط','الأرباح المؤكدة','لا توجد بيانات','ابدأ','إيقاف','المفتاح','السجل','موقع MindGrid','المدفوعات بعد إطلاق النظام','CPU / GPU — المهام','الكم — قيد التطوير','إخفاء','إظهار','حالة الشبكة','انتظار المهام','اتصال آمن','الميزات','قيد التطوير','الجلسة']};
let lang=localStorage.getItem('mg-global-language')||(navigator.language||'en').split('-')[0];if(!words[lang])lang='en';
let collapsed=true;
const css=document.createElement('style');css.textContent=`
#${ID}{position:fixed;inset:0;z-index:2147483640;background:linear-gradient(130deg,#07101f,#0b1932 60%,#0a1023);color:#eaf2ff;font:14px/1.5 system-ui,-apple-system,'Segoe UI',sans-serif;overflow:auto;box-sizing:border-box}
#${ID}.collapsed{background:transparent;pointer-events:none;overflow:visible}#${ID}.collapsed .mini{pointer-events:auto}#${ID} *{box-sizing:border-box}#${ID} button,#${ID} select{font:inherit}#${ID} .shell{min-height:100vh;display:grid;grid-template-columns:238px minmax(0,1fr)}#${ID} .side{background:#091328;border-right:1px solid #223453;padding:27px 15px;display:flex;flex-direction:column;gap:28px}#${ID} .brand{display:flex;align-items:center;gap:11px;padding:4px 10px;font-size:21px;font-weight:850;letter-spacing:-.6px}#${ID} .brandmark{width:39px;height:39px;border-radius:12px;background:linear-gradient(135deg,#36e5c0,#3a75ff);display:grid;place-items:center;color:#061324;font-size:23px;box-shadow:0 0 24px #25d6c444}#${ID} .nav{display:grid;gap:7px}#${ID} button{border:1px solid transparent;border-radius:12px;cursor:pointer;transition:background .16s,border-color .16s,transform .12s,box-shadow .16s,filter .16s}#${ID} button:hover{filter:brightness(1.15);transform:translateY(-2px);box-shadow:0 7px 18px #0005}#${ID} button:active{transform:translateY(1px) scale(.975);filter:brightness(.88);box-shadow:inset 0 3px 9px #0007}#${ID} button:focus-visible,#${ID} select:focus-visible{outline:3px solid #65ebf3;outline-offset:2px}#${ID} button:disabled{opacity:.45;cursor:not-allowed;transform:none;filter:none;box-shadow:none}#${ID} .nav button{text-align:left;color:#adbfdd;background:transparent;padding:12px 15px;font-weight:650}#${ID} .nav button:hover{background:#20375d;color:white}#${ID} .nav button.active{background:linear-gradient(100deg,#214d72,#163d55);border-color:#327a8b;color:#a8ffed}#${ID} .sidefoot{margin-top:auto;padding:14px 10px;color:#8497b9;font-size:12px}#${ID} .main{padding:30px clamp(20px,4vw,64px) 40px;max-width:1500px;width:100%;margin:auto}#${ID} .top{display:flex;align-items:center;justify-content:space-between;gap:15px;flex-wrap:wrap}#${ID} h1{font-size:clamp(25px,3vw,38px);letter-spacing:-1.1px;margin:26px 0 5px;color:white}#${ID} .sub{color:#9aafd0;margin:0 0 27px}#${ID} .chip{display:inline-flex;align-items:center;gap:9px;border:1px solid #2d4666;background:#13243e;padding:9px 14px;border-radius:50px;color:#d7e6fa}#${ID} .dot{width:9px;height:9px;background:#fa7a86;border-radius:50%;box-shadow:0 0 14px #fa7a8677}#${ID} .dot.online{background:#3de9a4;box-shadow:0 0 14px #3de9a477}#${ID} .dot.connecting{background:#ffcd68}#${ID} select{background:#152742;color:#eaf2ff;border:1px solid #365174;border-radius:10px;padding:9px 12px;cursor:pointer}#${ID} .hero{padding:28px;border:1px solid #315276;border-radius:24px;background:radial-gradient(ellipse at 90% 0%,#1b4d71 0%,transparent 53%),linear-gradient(120deg,#112b45,#101d37);box-shadow:0 15px 42px #0003}#${ID} .hero h2{margin:0 0 8px;font-size:25px;letter-spacing:-.5px}#${ID} .hero p{margin:0 0 20px;color:#adc6df}#${ID} .actions{display:flex;gap:11px;flex-wrap:wrap}#${ID} .btn{padding:12px 20px;font-weight:750;border:1px solid #3b5b82;background:#233a60;color:white}#${ID} .btn.primary{background:linear-gradient(105deg,#42e5bf,#28a9e6);border-color:#56f0d3;color:#052336;box-shadow:0 7px 22px #17b6b33d}#${ID} .btn.primary:hover{box-shadow:0 10px 28px #16e7b16b;filter:brightness(1.12)}#${ID} .btn.danger{background:#3c263c;border-color:#9d5275;color:#ffd8e4}#${ID} .stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:15px;margin:19px 0}#${ID} .stat,#${ID} .card{background:#111f36;border:1px solid #263d5b;border-radius:18px;padding:21px}#${ID} .stat span{color:#9bafcd;font-size:13px}#${ID} .stat strong{display:block;font-size:clamp(18px,2.5vw,30px);color:#fff;margin-top:9px;overflow-wrap:anywhere}#${ID} .lower{display:grid;grid-template-columns:1.2fr 1fr;gap:15px}#${ID} .card h3{margin:0 0 15px;font-size:18px}#${ID} .cap{display:flex;gap:10px;align-items:center;padding:11px 0;border-bottom:1px solid #263955;color:#d7e5fa}#${ID} .cap:last-child{border:0}#${ID} .pill{margin-left:auto;color:#7fe5d2;font-size:12px}#${ID} pre{white-space:pre-wrap;word-break:break-word;max-height:190px;overflow:auto;color:#adc7d8;font-size:12px}#${ID} .muted{color:#91a8c8}#${ID} .msg{min-height:22px;color:#87e7d4;margin-top:12px}#${ID} .soon{padding:22px;border:1px solid #2d4766;border-radius:16px;background:#10243c}#${ID} .footer{color:#7793b6;margin-top:20px;font-size:12px}#${ID} .hide{display:none!important}#${ID} .mini{position:fixed;bottom:18px;right:18px;z-index:2147483642;background:linear-gradient(110deg,#36d9bc,#319bdc);color:#071c30;padding:13px 20px;font-weight:800;border-radius:16px;box-shadow:0 8px 30px #0009}#${ID} .mini.hide{display:none}#${ID} .hidebutton{background:#1a3252;color:#cfe8f8;border:1px solid #335473;padding:9px 14px}
@media(max-width:900px){#${ID} .shell{grid-template-columns:75px minmax(0,1fr)}#${ID} .brand .brandtext,#${ID} .nav .navtext,#${ID} .sidefoot{display:none}#${ID} .side{padding:20px 10px}#${ID} .nav button{text-align:center;padding:12px 5px}#${ID} .stats{grid-template-columns:repeat(2,minmax(0,1fr))}#${ID} .lower{grid-template-columns:1fr}}@media(max-width:530px){#${ID} .shell{grid-template-columns:1fr}#${ID} .side{padding:12px;gap:8px}#${ID} .brand{font-size:16px}#${ID} .brand .brandtext{display:inline}#${ID} .nav{display:flex;overflow-x:auto}#${ID} .nav button{min-width:45px}#${ID} .main{padding:16px}#${ID} .stats{gap:9px}#${ID} .stat{padding:12px}#${ID} .hero{padding:18px}}
`;document.head.appendChild(css);
const el=document.createElement('div');el.id=ID;el.innerHTML=`<div class="shell"><aside class="side"><div class="brand"><span class="brandmark">✦</span><span class="brandtext">MindGrid <span style="color:#54e3c4">AI</span></span></div><nav class="nav" id="mg-nav"></nav><div class="sidefoot">MindGrid AI · V5 Global<br>CPU · GPU · QPU roadmap</div></aside><main class="main"><div class="top"><span class="chip"><span class="dot" id="mg-dot"></span><span id="mg-state"></span></span><div style="display:flex;gap:10px;align-items:center"><select id="mg-lang" aria-label="Language"></select><button class="hidebutton" id="mg-hide"></button></div></div><section id="mg-home"><h1 data-t="8"></h1><p class="sub" data-t="9"></p><div class="hero"><h2>MindGrid AI <span style="color:#56edca">Worker</span></h2><p id="mg-detail" data-t="30"></p><div class="actions"><button class="btn primary" id="mg-start" data-t="19"></button><button class="btn danger" id="mg-stop" data-t="20"></button><button class="btn" id="mg-key" data-t="21"></button></div><div class="msg" id="mg-msg" role="status"></div></div><div class="stats"><div class="stat"><span data-t="14"></span><strong id="mg-time">00:00:00</strong></div><div class="stat"><span data-t="15"></span><strong id="mg-jobs">0</strong></div><div class="stat"><span data-t="16"></span><strong id="mg-points">0</strong></div><div class="stat"><span data-t="17"></span><strong id="mg-money">—</strong></div></div><div class="lower"><div class="card"><h3 data-t="32"></h3><div class="cap"><span>🖥️</span><span data-t="25"></span><span class="pill">CPU / GPU</span></div><div class="cap"><span>⚛️</span><span data-t="26"></span><span class="pill" data-t="33"></span></div><div class="footer" data-t="24"></div></div><div class="card"><h3 data-t="22"></h3><pre id="mg-log"></pre></div></div></section><section id="mg-other" class="hide"><h1 id="mg-other-title"></h1><div class="soon"><strong data-t="33"></strong><p class="muted" id="mg-other-description"></p><button class="btn" id="mg-site" data-t="23"></button></div></section><div class="footer" data-t="31"></div></main></div><button class="mini hide" id="mg-show" data-t="28"></button>`;document.body.appendChild(el);
const $=id=>el.querySelector('#'+id), t=i=>words[lang][i];
const icons=['⌂','◈','⛏','◉','⇄','◷','◎','⚙'];let selected=0;
function draw(){el.dir=lang==='ar'?'rtl':'ltr';el.querySelectorAll('[data-t]').forEach(e=>e.textContent=t(Number(e.dataset.t)));$('mg-nav').innerHTML='';for(let i=0;i<8;i++){const b=document.createElement('button');b.className=i===selected?'active':'';b.innerHTML=`<span aria-hidden="true">${icons[i]}</span> <span class="navtext"></span>`;b.querySelector('.navtext').textContent=t(i);b.title=t(i);b.onclick=()=>{selected=i;draw();};$('mg-nav').appendChild(b)}$('mg-home').classList.toggle('hide',selected!==0&&selected!==1);$('mg-other').classList.toggle('hide',selected===0||selected===1);$('mg-other-title').textContent=t(selected);$('mg-other-description').textContent=t(24);$('mg-lang').value=lang;}
for(const k of Object.keys(words)){const o=document.createElement('option');o.value=k;o.textContent=k.toUpperCase();$('mg-lang').appendChild(o)}
$('mg-lang').onchange=()=>{lang=$('mg-lang').value;localStorage.setItem('mg-global-language',lang);draw();refresh()};
function toggle(v){collapsed=v;el.classList.toggle('collapsed',v);el.querySelector('.shell').classList.toggle('hide',v);$('mg-show').classList.toggle('hide',!v)}$('mg-hide').onclick=()=>toggle(true);$('mg-show').onclick=()=>toggle(false);
async function api(n){try{const fn=window.pywebview?.api?.[n];return fn?await fn():null}catch(e){$('mg-msg').textContent=String(e);return null}}
for(const [id,n] of [['mg-start','start'],['mg-stop','stop'],['mg-key','configure_key'],['mg-site','open_browser']])$(id).onclick=async()=>{const r=await api(n);if(r?.message)$('mg-msg').textContent=r.message;refresh()};
let busy=false;async function refresh(){if(busy)return;busy=true;try{const s=await api('status');if(!s)return;const st=s.state||'offline';$('mg-dot').className='dot '+st;$('mg-state').textContent=st==='online'?t(10):st==='connecting'?t(11):st==='error'?t(13):t(12);$('mg-detail').textContent=st==='online'?t(30):(s.detail||t(12));$('mg-jobs').textContent=String(s.jobs_session||0);$('mg-points').textContent=String(s.points_session||0);$('mg-money').textContent=s.earnings==null?t(18):String(s.earnings);const n=Math.max(0,Number(s.seconds_session)||0);$('mg-time').textContent=[Math.floor(n/3600),Math.floor(n%3600/60),Math.floor(n%60)].map(x=>String(x).padStart(2,'0')).join(':');$('mg-log').textContent=(s.logs||[]).join('\n');$('mg-start').disabled=st==='online'||st==='connecting';$('mg-stop').disabled=st==='offline';}finally{busy=false}}
draw();toggle(true);refresh();setInterval(refresh,1500);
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
        try:
            if keyring.get_password(KEY_SERVICE, KEY_ACCOUNT):
                controller.start()
        except Exception as exc:
            controller.log('Connection error: ' + str(exc))
    webview.start(startup, gui='edgechromium', debug=False)
    controller.stop_event.set()

if __name__ == '__main__':
    main()
