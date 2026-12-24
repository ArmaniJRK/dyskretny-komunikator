#!/usr/bin/env python3
"""GUI komunikatora: lokalny serwer HTTP (tylko stdlib), jedna strona
zoptymalizowana pod telefon. Uruchomienie w Termuxie:

    python gui.py [--address-book address_book.json] [--port 8765]
                  [--listen-port 5005] [--passphrase HASLO] [--dnd]

Potem w przeglądarce telefonu: http://127.0.0.1:8765

Zasady bez zmian: łączyć się może tylko friend+enabled z książki,
audio płynie dopiero po akceptacji (CallManager.audio_allowed),
obcy nie ma wstępu. Bramka zgody nadawcy właściciela lokalnego
(sender_consent.py) działa też w GUI: jawne akcje (Połącz, Wyślij
wiadomość, komendy zadzwon/mysl/powiedz/wiadomosc, PTT) to zgoda
na tę jedną transmisję, transmisje w tle wymagają zgoda wlacz
(przycisk albo komenda w polu Komenda), zgoda wylacz natychmiast
je zatrzymuje i czyści kolejkę myśli. GUI steruje prawdziwymi obiektami AddressBook
i Communicator; sesja UDP powstaje przy pierwszym połączeniu do
znajomego (albo od razu, gdy podasz --user ID znajomego).
Audio: jeśli dostępny jest sounddevice, GUI otwiera mikrofon i
głośnik tak jak Communicator.run(); bez sounddevice działa
sygnalizacja i komendy, ale bez dźwięku (status pokazuje to wprost).
Serwer słucha tylko na 127.0.0.1 — nie wystawiaj go na zewnątrz.
"""
from __future__ import annotations

import argparse
import json
from array import array
import pathlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from communicator import (
    AddressBook, BookMode, CallState, Communicator, Relation,
    command_help_text, parse_thought_command, rms_level,
    SAMPLES_PER_FRAME, USER_ALL, USER_NOONE,
)
from chatbot import CHATBOT_ID, CHATBOT_LABEL, ChatbotError, ChatbotSession
from sender_consent import CATEGORY_TELEMETRY, SenderConsentGate
from telemetry import configure_telemetry

PAGE = """<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Komunikator</title>
<link rel="icon" type="image/png" href="/icon.png">
<style>
:root{color-scheme:dark;--panel:#131e2d;--line:#293b50;--text:#e7eef7;--muted:#91a5bb;--accent:#4f9cf9}
*{box-sizing:border-box}body{font-family:Inter,system-ui,sans-serif;margin:0;background:radial-gradient(ellipse at top,#17283c,#0b1220 60%);color:var(--text);min-height:100vh}
header{padding:16px 20px;background:#111c2bd9;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:5;backdrop-filter:blur(14px)}h1{font-size:21px;margin:0;font-weight:750}h2{font-size:16px;margin:0 0 12px}#status{margin-top:7px;font-size:13px;color:var(--muted)}
section{padding:14px 18px;margin:10px auto;max-width:980px;background:#111c2bdb;border:1px solid var(--line);border-radius:16px;box-shadow:0 10px 28px #0002}
button{font:600 14px system-ui;padding:11px 15px;margin:4px;border:1px solid #354b63;border-radius:11px;background:#1b2a3c;color:var(--text);min-width:110px;cursor:pointer;transition:.15s}button:hover{background:#263b53;border-color:#58799c}button:active{transform:translateY(1px)}button:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}button:disabled{opacity:.35;cursor:not-allowed}
.big{width:100%;padding:13px;font-size:15px}.call{background:#155b48;border-color:#237d65}.danger{background:#622d38;border-color:#8c3d4d}.warn{background:#5b481e;border-color:#81652a}
.user{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px;margin:7px 0;background:var(--panel);border:1px solid var(--line);border-radius:12px;flex-wrap:wrap}.user button{min-width:0;padding:9px 13px}.meta{font-size:12px;color:var(--muted)}
input{width:100%;font:inherit;font-size:15px;padding:12px 14px;border-radius:11px;border:1px solid var(--line);background:#0b1421;color:var(--text);margin:5px 0}#log{white-space:pre-wrap;font-size:13px;color:#b9c9d6;margin-top:8px}#chat{display:flex;flex-direction:column;gap:7px;max-height:50vh;overflow-y:auto;padding:5px 0}.msg{max-width:85%;padding:10px 13px;border-radius:14px;background:#1a2a3d;align-self:flex-start;white-space:pre-wrap;word-break:break-word}.msg.out{align-self:flex-end;background:#155b48}.msg .meta{display:block;margin-top:4px}
#contact-menu button{min-width:0}#diag-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:9px}.metric{padding:12px;background:var(--panel);border:1px solid var(--line);border-radius:12px}.slider-row{padding:9px 2px}.slider-row label{display:flex;justify-content:space-between;font-size:13px;color:var(--muted)}input[type=range]{accent-color:var(--accent);padding:0;margin:12px 0;cursor:pointer}.metric .value{font-size:21px;font-weight:750;margin-top:5px;font-variant-numeric:tabular-nums}.diag-row{display:flex;justify-content:space-between;gap:12px;padding:8px 2px;border-bottom:1px solid var(--line);font-size:13px}.state-pill{border-radius:99px;padding:4px 9px;background:#293b50;color:#c5d5e5;font-size:11px;font-weight:700}
@media(max-width:600px){section{margin:8px 9px;padding:12px;border-radius:13px}header{padding:13px 15px}button{min-width:calc(50% - 12px)}.big{min-width:100%}.user button{min-width:0}}
</style></head><body>
<header><h1>📞 Komunikator</h1><div id="status">Ładowanie…</div></header>
<section id="diagnostics">
<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:12px"><h2 style="margin:0">📶 Jakość połączenia</h2><span id="diag-state" class="state-pill">Brak pomiaru</span></div>
<div id="diag-grid"><div class="metric"><div class="meta">RTT</div><div class="value" id="diag-rtt">—</div></div><div class="metric"><div class="meta">Jitter</div><div class="value" id="diag-jitter">—</div></div><div class="metric"><div class="meta">Utracone pakiety</div><div class="value" id="diag-loss">—</div></div><div class="metric"><div class="meta">Bitrate audio</div><div class="value" id="diag-bitrate">—</div></div></div>
<div class="diag-row"><span>Kodek</span><b id="diag-codec">—</b></div><div class="diag-row"><span>Trasa</span><b id="diag-route">—</b></div><div class="diag-row"><span>ICE / DTLS</span><b id="diag-security">—</b></div><div class="diag-row"><span>Mikrofon · odbiór · wysyłanie · odtwarzanie</span><b id="diag-audio">—</b></div><div class="meta" id="diag-note" style="margin-top:8px">Dane pojawią się po uruchomieniu WebRTC. Brak danych nie jest pokazywany jako zero.</div>
</section>
<section>
<button id="btn-accept" class="call" onclick="act('accept')">✅ Odbierz</button>
<button id="btn-reject" class="danger" onclick="act('reject')">🚫 Odrzuć</button>
<button id="btn-end" class="danger" onclick="act('end')">📴 Rozłącz</button>
<button id="btn-dnd" class="warn" onclick="act('dnd')">🔕 DND</button>
<button id="btn-ptt" class="big" onclick="act('ptt')">🎙️ Nadawanie (PTT)</button>
<button id="btn-consent" class="big warn" onclick="act('consent_toggle')">🛑 Zgoda na transmisje w tle: wyłączona</button>
<button id="btn-chatbot" class="big" onclick="act('chatbot_toggle')">🤖 Chatbot (bot, nie człowiek): wyłączony</button>
<button id="btn-rtt" class="big" onclick="act('rtt_toggle')">⌨️ RTT (tekst na żywo): wyłączony</button>
</section>
<section><h2>RTT — tekst na żywo</h2>
<div id="rtt-peer" class="meta">RTT działa tylko w zaakceptowanym połączeniu, gdy obie strony włączą je u siebie.</div>
<div id="rtt-history"></div>
<input id="rtt" placeholder="Pisz tu — znaki idą na żywo do rozmówcy…"
 oninput="rttInput()" onkeydown="if(event.key==='Enter')rttEnter()">
</section>
<section id="audio-settings"><h2>🎚️ Ustawienia dźwięku</h2>
<div class="slider-row"><label for="mic-gain">Wzmocnienie mikrofonu <b id="mic-gain-value">100%</b></label><input id="mic-gain" type="range" min="0" max="200" value="100" step="5" oninput="showSliderValue('mic-gain','mic-gain-value','%')" onchange="saveAudioSettings()"></div>
<div class="slider-row"><label for="output-volume">Głośność odtwarzania <b id="output-volume-value">100%</b></label><input id="output-volume" type="range" min="0" max="200" value="100" step="5" oninput="showSliderValue('output-volume','output-volume-value','%')" onchange="saveAudioSettings()"></div>
<div class="slider-row"><label for="vad-threshold">Próg aktywacji głosu <b id="vad-threshold-value">0</b></label><input id="vad-threshold" type="range" min="0" max="3000" value="0" step="25" oninput="showSliderValue('vad-threshold','vad-threshold-value','')" onchange="saveAudioSettings()"></div>
<div class="meta">Ustawienia działają lokalnie. 0% wycisza dany tor; próg 0 wyłącza filtr VAD.</div>
</section>
<section><h2>Wiadomości</h2><div id="chat-peer" class="meta"></div>
<div id="chat"></div>
<input id="msg" placeholder="Wiadomość tekstowa do znajomego…"
 onkeydown="if(event.key==='Enter')sendMsg()">
<button class="big call" onclick="sendMsg()">💬 Wyślij wiadomość</button>
</section>
<section><h2>Książka adresowa</h2><div id="users"></div></section>
<section><h2>Komenda</h2>
<input id="cmd" placeholder="np. ksiazka, polacz bakita / rozlacz / zgoda wlacz / zgoda wylacz"
 onkeydown="if(event.key==='Enter')sendCmd()">
<button class="big" onclick="sendCmd()">Wyślij komendę</button>
<div id="log"></div></section>
<script>
// Telemetria OpenTelemetry (js/telemetry.js): domyślnie wyłączona,
// moduł ładuje się tylko z parametrem ?telemetry=1 w adresie.
// Zdarzenia niosą tylko typ i wynik — bez treści i bez kontaktów.
window.__telemetry = null;
if(new URLSearchParams(location.search).get('telemetry')==='1'){
  import('/telemetry.js')
    .then(m=>m.initTelemetryFromLocation())
    .then(t=>{window.__telemetry=t;})
    .catch(()=>{});
}
function trecord(event, outcome, attrs){
  // zgoda wylacz w GUI zatrzymuje też telemetrię strony.
  if(window.__consentDisabled) return;
  if(window.__telemetry) window.__telemetry.record(event, outcome, attrs||{});
}
function lengthBucket(n){
  return n<=0?'0':n<=10?'1-10':n<=50?'11-50':n<=200?'51-200':
    n<=1000?'201-1000':'1000+';
}
async function api(path, body){
  const r = await fetch(path, body ? {method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify(body)} : {});
  return r.json();
}
function log(t){document.getElementById('log').textContent=t;}
async function act(a){
  trecord({accept:'call.accept',reject:'call.reject',end:'call.end'}[a]
    ||'gui.action', 'ok');
  const s=await api('/api/action',{action:a});
  if(s.message)log(s.message); refresh(s);}
async function call(id){trecord('call.initiate','ringing');
  const s=await api('/api/action',
  {action:'call',user_id:id}); if(s.message)log(s.message); refresh(s);}
async function sendMsg(){const i=document.getElementById('msg');
  trecord('message.text','sent',{direction:'out',
    length_bucket:lengthBucket(i.value.length)});
  const s=await api('/api/message',{text:i.value}); i.value='';
  if(s.message)log(s.message); refresh(s);}
async function chatWith(id){const s=await api('/api/action',
  {action:'chat',user_id:id}); if(s.message)log(s.message); refresh(s);
  document.getElementById('msg').focus();}
function closeContactMenu(){const m=document.getElementById('contact-menu');if(m)m.remove();}
function showContactMenu(event,u){
  event.preventDefault();closeContactMenu();
  const menu=document.createElement('div');menu.id='contact-menu';
  menu.style.cssText='position:fixed;z-index:20;left:'+Math.max(8,Math.min(event.clientX,innerWidth-190))+'px;top:'+Math.max(8,Math.min(event.clientY,innerHeight-130))+'px;background:#17283b;border:1px solid #49617b;border-radius:12px;padding:7px;min-width:175px;box-shadow:0 12px 32px #0009';
  const add=(label,fn,disabled)=>{const b=document.createElement('button');b.textContent=label;b.style.cssText='display:block;width:100%;text-align:left;margin:2px 0;min-width:0';b.disabled=!!disabled;b.onclick=()=>{closeContactMenu();fn();};menu.appendChild(b);};
  add('📞 Połącz',()=>call(u.id),!u.can_connect);
  add('💬 Napisz',()=>chatWith(u.id),!u.can_connect);
  add('Kopiuj ID',()=>{if(navigator.clipboard)navigator.clipboard.writeText(u.id);},false);
  document.body.appendChild(menu);
}
document.addEventListener('click',e=>{if(!e.target.closest('#contact-menu')&&!e.target.closest('[aria-label="Menu kontaktu"]'))closeContactMenu();});
let rttTimer=null;
async function rttInput(){const i=document.getElementById('rtt');
  clearTimeout(rttTimer);
  rttTimer=setTimeout(async()=>{
    const s=await api('/api/rtt',{text:i.value});
    if(s.message)log(s.message); refresh(s);},120);}
async function rttEnter(){const i=document.getElementById('rtt');
  const s=await api('/api/rtt',{text:i.value,newline:true});
  i.value=''; if(s.message)log(s.message); refresh(s);}
async function sendCmd(){const i=document.getElementById('cmd');
  const s=await api('/api/command',{text:i.value}); i.value='';
  if(s.message)log(s.message); refresh(s);}
function showSliderValue(id,label,unit){document.getElementById(label).textContent=document.getElementById(id).value+(unit||'');}
async function saveAudioSettings(){
 const s=await api('/api/settings',{mic_gain:Number(document.getElementById('mic-gain').value)/100,output_volume:Number(document.getElementById('output-volume').value)/100,vad_threshold:Number(document.getElementById('vad-threshold').value)});
 if(s.message)log(s.message);refresh(s);
}
function metric(id,value,unit){document.getElementById(id).textContent=value===null||value===undefined?'—':value+(unit||'');}
function updateDiagnostics(s){
 const w=s.webrtc||{},a=s.audio_io||{};
 document.getElementById('diag-state').textContent=(w.transport||'off')+' · '+(w.state||'idle');
 metric('diag-rtt',w.rtt_ms,' ms');metric('diag-jitter',w.jitter_ms,' ms');
 const lost=w.packets_lost,recv=w.packets_received;
 metric('diag-loss',lost===undefined||lost===null?null:(recv>0?(100*lost/(lost+recv)).toFixed(2):lost),'%');
 const bi=w.bitrate_in_bps,bo=w.bitrate_out_bps;
 metric('diag-bitrate',bi===undefined&&bo===undefined?null:Math.round(((bi||0)+(bo||0))/1000),' kb/s');
 document.getElementById('diag-codec').textContent=w.codec||'—';
 document.getElementById('diag-route').textContent=w.route||'—';
 document.getElementById('diag-security').textContent=(w.ice_state||'—')+' / '+(w.dtls_state||'—');
 const yes=v=>v?'✓':'—';
 document.getElementById('diag-audio').textContent='Mic '+yes(a.microphone)+' · RX '+yes(a.receiving)+' · TX '+yes(a.sending)+' · audio '+yes(a.playback);
 document.getElementById('diag-note').textContent=w.error||(w.transport!=='webrtc'?'Aktywny transport: '+(w.transport||'brak')+'. Szczegółowe RTCStats wymagają WebRTC.':(w.metrics_available===false?'Backend nie udostępnia pełnych statystyk RTC.':'Pomiary RTCStats odświeżane automatycznie. Brak danych nie jest zerem.'));
}
function refresh(s){
  updateDiagnostics(s);
  const as=s.audio_settings||{};
  for(const [id,key,mult] of [['mic-gain','mic_gain',100],['output-volume','output_volume',100],['vad-threshold','vad_threshold',1]]){
    const el=document.getElementById(id);
    if(document.activeElement!==el && as[key]!==undefined){el.value=Math.round(as[key]*mult);showSliderValue(id,id+'-value',id==='vad-threshold'?'':'%');}
  }
  const st=document.getElementById('status');
  st.textContent=s.status_text;
  st.className=s.call_state==='ringing'?'ringing':
    (s.call_state==='connected'?'connected':'');
  document.getElementById('btn-accept').disabled=s.call_state!=='ringing';
  document.getElementById('btn-reject').disabled=s.call_state!=='ringing';
  document.getElementById('btn-end').disabled=s.call_state==='idle';
  document.getElementById('btn-ptt').textContent=s.transmitting?
    '🎙️ Nadawanie: WŁĄCZONE (dotknij, aby wyłączyć)':
    '🎙️ Nadawanie (PTT)';
  document.getElementById('btn-dnd').textContent=s.dnd?
    '🔕 DND: WŁĄCZONE':'🔕 DND';
  const consent=s.sender_consent||{};
  window.__consentDisabled=!!consent.explicitly_disabled;
  document.getElementById('btn-consent').textContent=
    consent.automatic_enabled?
    '✅ Zgoda na transmisje w tle: WŁĄCZONA (dotknij, aby wyłączyć)':
    '🛑 Zgoda na transmisje w tle: wyłączona (dotknij, aby włączyć)';
  const bot=s.chatbot||{};
  document.getElementById('btn-chatbot').textContent=bot.enabled?
    '🤖 Chatbot (bot, nie człowiek): WŁĄCZONY (dotknij, aby wyłączyć)':
    '🤖 Chatbot (bot, nie człowiek): wyłączony (dotknij, aby włączyć)';
  const rtt=s.rtt||{};
  document.getElementById('btn-rtt').textContent=rtt.local_enabled?
    '⌨️ RTT (tekst na żywo): WŁĄCZONY u Ciebie'+
    (rtt.peer_enabled?' i u rozmówcy':' (rozmówca jeszcze nie włączył)')+
    ' — dotknij, aby wyłączyć':
    '⌨️ RTT (tekst na żywo): wyłączony (dotknij, aby włączyć w połączeniu)';
  document.getElementById('rtt-peer').textContent=
    (rtt.history&&rtt.history.length?
      rtt.history.map(h=>'RTT rozmówca: '+h).join('  ')+'  ':'')+
    (rtt.current?'RTT rozmówca pisze: '+rtt.current:
      'RTT działa tylko w zaakceptowanym połączeniu, gdy obie strony włączą je u siebie.');
  document.getElementById('chat-peer').textContent=s.peer?
    'Rozmowa z: '+s.peer.display_name+' ('+s.peer.id+')':
    'Wybierz znajomego przyciskiem 💬 Napisz w książce.';
  const chat=document.getElementById('chat'); chat.innerHTML='';
  for(const m of (s.messages||[])){
    const d=document.createElement('div');
    d.className='msg'+(m.direction==='out'?' out':'');
    const t=document.createElement('span'); t.textContent=m.text;
    const meta=document.createElement('span'); meta.className='meta';
    meta.textContent=m.from_name+' · '+
      new Date(m.ts).toLocaleTimeString()+
      (m.direction==='out'?' · '+m.status:'');
    d.appendChild(t); d.appendChild(meta); chat.appendChild(d);
  }
  chat.scrollTop=chat.scrollHeight;
  const box=document.getElementById('users'); box.innerHTML='';
  for(const u of s.users){
    const d=document.createElement('div'); d.className='user';
    d.addEventListener('contextmenu',e=>showContactMenu(e,u));
    const left=document.createElement('div');
    left.innerHTML='<b></b> <span class="meta"></span>';
    left.querySelector('b').textContent=
      (u.dog_flag?'🐕 ':'')+u.display_name;
    left.querySelector('.meta').textContent=
      u.id+' · '+u.relation_label+(u.enabled?'':' · wyłączony');
    d.appendChild(left);
    if(u.can_connect){
      const b=document.createElement('button'); b.className='call';
      b.textContent='Połącz'; b.onclick=()=>call(u.id); d.appendChild(b);
      const w=document.createElement('button');
      w.textContent='💬 Napisz'; w.onclick=()=>chatWith(u.id);
      d.appendChild(w);
    }
    const more=document.createElement('button');more.textContent='⋯';more.setAttribute('aria-label','Menu kontaktu');more.onclick=e=>showContactMenu({preventDefault:()=>{},clientX:e.clientX,clientY:e.clientY},u);d.appendChild(more);
    box.appendChild(d);
  }
}
async function poll(){try{refresh(await api('/api/state'));}catch(e){}}
poll(); setInterval(poll,1500);
</script></body></html>
"""


class GuiBackend:
    """Stan GUI na prawdziwych obiektach książki i sesji."""

    def __init__(self, book: AddressBook, *, book_path=None,
                 passphrase: str | None = None, listen_port: int = 5005,
                 dnd: bool = False, session_factory=None,
                 telemetry=None, tts: str | None = None,
                 piper_tts=None, sender_consent=None, chatbot=None):
        self.book = book
        self.book_path = book_path
        self.passphrase = passphrase
        self.listen_port = listen_port
        self.dnd = dnd
        self.session: Communicator | None = None
        self.book_mode = BookMode()
        self.audio_note = "audio: sesja jeszcze nieutworzona"
        self.mic_gain = 1.0
        self.output_volume = 1.0
        self.vad_threshold = None
        self._mic_last_callback = 0.0
        self._playback_last_write = 0.0
        self._lock = threading.RLock()
        self.telemetry = telemetry
        # Bramka zgody nadawcy właściciela lokalnego: istnieje też
        # przed sesją, więc zgoda wylacz działa od razu w GUI.
        self.sender_consent = sender_consent or SenderConsentGate()
        if telemetry is not None and getattr(telemetry, "enabled",
                                             False) \
                and not self.sender_consent.explicitly_disabled:
            self.sender_consent.enable_category(CATEGORY_TELEMETRY)
            attach = getattr(telemetry, "attach_sender_consent", None)
            if attach is not None:
                attach(self.sender_consent)
        self.tts = tts
        self.piper_tts = piper_tts
        # Chatbot: osobny kontakt-bot, nie człowiek i nie znajomy,
        # domyślnie wyłączony; działa też bez sesji ze znajomym.
        self.chatbot = chatbot or ChatbotSession.from_env()
        _bot = book.chatbot_contact()
        if _bot is not None and _bot.enabled:
            self.chatbot.enabled = True
        self.sender_consent.on_disable(self.chatbot.clear_history)
        self._rtt_last_input = ""
        self._session_factory = session_factory or self._make_session

    def _make_session(self, user_id: str) -> Communicator:
        return Communicator(
            address_book=self.book, peer_user_id=user_id,
            listen_port=self.listen_port, passphrase=self.passphrase,
            dnd=self.dnd, address_book_path=self.book_path,
            telemetry=self.telemetry, tts=self.tts,
            piper_tts=self.piper_tts,
            sender_consent=self.sender_consent, chatbot=self.chatbot)

    def ensure_session(self, user_id: str) -> Communicator:
        """Sesja tylko dla friend+enabled; require_friend w
        konstruktorze Communicatora egzekwuje regułę."""
        with self._lock:
            if self.session is not None:
                if self.session.peer_user.id != user_id:
                    self.session.switch_peer(user_id)
                return self.session
            session = self._session_factory(user_id)
            if getattr(session, "sender_consent", None) \
                    is not self.sender_consent:
                # Sesja z własnej fabryki: bramka GUI jest tą jedną
                # bramką właściciela lokalnego dla tej sesji.
                session.attach_sender_consent(self.sender_consent)
            self.session = session
            self._start_session_threads(session)
            return session

    def _start_session_threads(self, session: Communicator) -> None:
        for target in (session._sender_loop, session._receiver_loop,
                       session._signaling_loop):
            threading.Thread(target=target, daemon=True).start()
        self._start_audio(session)

    def _start_audio(self, session: Communicator) -> None:
        try:
            import sounddevice as sd
        except Exception:
            self.audio_note = ("audio: brak sounddevice — sygnalizacja "
                               "działa, dźwięk nie")
            return

        def on_input(indata, frames, time_info, status):
            self._mic_last_callback = time.monotonic()
            pcm = bytes(indata)
            if session.voice_isolator is not None:
                pcm = session.voice_isolator.process(pcm)
            if self.mic_gain != 1.0:
                samples = array("h")
                samples.frombytes(pcm)
                samples = array("h", (max(-32768, min(32767, round(v * self.mic_gain))) for v in samples))
                pcm = samples.tobytes()
            session._feed_speech(pcm)
            threshold = (session.config.vad_threshold if self.vad_threshold is None
                         else self.vad_threshold)
            if threshold > 0 and rms_level(pcm) < threshold:
                return
            # Bramka zgody nadawcy: ramka tylko przy jawnym PTT
            # i zaakceptowanym połączeniu.
            session.enqueue_mic_frame(pcm)

        def audio_loop():
            try:
                with sd.RawInputStream(
                        samplerate=session.config.sample_rate,
                        blocksize=SAMPLES_PER_FRAME, dtype="int16",
                        channels=session.config.channels,
                        device=session.input_device, callback=on_input), \
                        sd.RawOutputStream(
                            samplerate=session.config.sample_rate,
                            blocksize=SAMPLES_PER_FRAME, dtype="int16",
                            channels=session.config.channels,
                            device=session.output_device) as output:
                    self.audio_note = "audio: mikrofon i głośnik aktywne"
                    while not session.stop_event.is_set():
                        try:
                            pcm = session._play_queue.get(timeout=0.2)
                        except Exception:
                            continue
                        with session._stream_lock:
                            if self.output_volume != 1.0:
                                samples = array("h")
                                samples.frombytes(pcm)
                                samples = array("h", (max(-32768, min(32767, round(v * self.output_volume))) for v in samples))
                                pcm = samples.tobytes()
                            output.write(pcm)
                            self._playback_last_write = time.monotonic()
            except Exception as exc:
                self.audio_note = f"audio: niedostępne ({exc})"

        threading.Thread(target=audio_loop, daemon=True).start()

    def set_audio_settings(self, payload: dict) -> str:
        """Ustawienia audio lokalnego właściciela; zakresy są ograniczone."""
        try:
            if "mic_gain" in payload:
                value = float(payload["mic_gain"])
                if not 0.0 <= value <= 2.0: raise ValueError
                self.mic_gain = value
            if "output_volume" in payload:
                value = float(payload["output_volume"])
                if not 0.0 <= value <= 2.0: raise ValueError
                self.output_volume = value
            if "vad_threshold" in payload:
                value = float(payload["vad_threshold"])
                if not 0.0 <= value <= 3000.0: raise ValueError
                self.vad_threshold = value
        except (TypeError, ValueError):
            return "Nieprawidłowe ustawienia audio (poza dozwolonym zakresem)."
        return "Ustawienia audio zastosowane lokalnie."

    # -- akcje -----------------------------------------------------
    def set_sender_consent(self, enabled: bool) -> str:
        """zgoda wlacz/wylacz z GUI (przycisk albo komenda)."""
        with self._lock:
            if self.session is not None:
                self.session.set_sender_consent(enabled)
            elif enabled:
                self.sender_consent.enable_automatic()
            else:
                self.sender_consent.disable()
            return ("Zgoda nadawcy: transmisje automatyczne/w tle "
                    + ("WŁĄCZONE. Wyłączenie: zgoda wylacz."
                       if enabled else
                       "WYŁĄCZONE. Kolejka myśli i wysyłki "
                       "wyczyszczona, nadawanie zatrzymane."))

    def set_chatbot_enabled(self, enabled: bool) -> str:
        """chatbot wlacz/wylacz z GUI: tylko właściciel lokalny."""
        with self._lock:
            try:
                self.book.set_chatbot_enabled(enabled)
            except ValueError as exc:
                return str(exc)
            self._save()
            if enabled:
                return (self.chatbot.enable() + " Pisz komendą: "
                        "wiadomosc do chatbota <tekst>.")
            self.chatbot.disable()
            return (f"{CHATBOT_LABEL} wyłączony, historia rozmowy "
                    "z botem wyczyszczona.")

    def ask_chatbot(self, text: str) -> str:
        """Wiadomość do bota z jawnej komendy; bramka zgody nadawcy."""
        with self._lock:
            cleaned = (text or "").strip()
            token = self.sender_consent.issue_explicit(
                "chatbot", peer_id=CHATBOT_ID, payload=cleaned)
            try:
                reply = self.chatbot.ask(
                    cleaned, consent_gate=self.sender_consent,
                    consent_token=token)
            except (ChatbotError, PermissionError, ValueError) as exc:
                self.sender_consent.revoke(token)
                return str(exc)
            return reply.formatted()

    def action(self, action: str, user_id: str | None = None) -> str:
        with self._lock:
            if action in ("consent_toggle", "consent_on",
                          "consent_off"):
                enabled = (not self.sender_consent.automatic_enabled
                           if action == "consent_toggle"
                           else action == "consent_on")
                return self.set_sender_consent(enabled)
            if action in ("chatbot_toggle", "chatbot_on",
                          "chatbot_off"):
                enabled = (not self.chatbot.enabled
                           if action == "chatbot_toggle"
                           else action == "chatbot_on")
                return self.set_chatbot_enabled(enabled)
            if action in ("rtt_toggle", "rtt_on", "rtt_off"):
                if self.session is None:
                    return ("RTT: brak sesji — najpierw połącz się "
                            "ze znajomym i poczekaj na akceptację.")
                enabled = (not self.session.rtt.local_enabled
                           if action == "rtt_toggle"
                           else action == "rtt_on")
                self.session.set_rtt_enabled(enabled)
                if not enabled:
                    self._rtt_last_input = ""
                status = self.session.rtt_status()
                return ("RTT włączony u Ciebie. Pisz w polu RTT; "
                        "znaki pójdą, gdy rozmówca też włączy RTT."
                        if status["local_enabled"] else
                        "RTT wyłączony. Strumień zatrzymany.")
            if action == "call":
                if not user_id:
                    return "Wybierz znajomego z książki."
                try:
                    session = self.ensure_session(user_id)
                except (PermissionError, RuntimeError, ValueError) as exc:
                    return str(exc)
                self.book_mode.exit()
                session.initiate_call()
                return f"Dzwonię do {session.peer_user.display_name}…"
            if action == "chat":
                if not user_id:
                    return "Wybierz znajomego z książki."
                try:
                    session = self.ensure_session(user_id)
                except (PermissionError, RuntimeError, ValueError) as exc:
                    return str(exc)
                return (f"Wiadomości z {session.peer_user.display_name} "
                        "— pisz poniżej. Bez połączenia głosowego.")
            if action == "dnd" and self.session is None:
                self.dnd = not self.dnd
                return ("Nie przeszkadzać: włączone (dzwonek ciszej)."
                        if self.dnd else "Nie przeszkadzać: wyłączone.")
            if self.session is None:
                return "Brak sesji — najpierw połącz się ze znajomym."
            session = self.session
            if action == "accept":
                session.accept_call()
                return "Połączono. Audio dopiero teraz płynie."
            if action == "reject":
                session.reject_call()
                return "Odrzucono połączenie."
            if action == "end":
                session.end_call()
                return "Rozłączono."
            if action == "dnd":
                session.toggle_dnd()
                self.dnd = session.call.availability.value == "dnd"
                return f"Dostępność: {session.call.availability.label_pl}"
            if action == "ptt":
                if not session.call.audio_allowed:
                    return ("Brak zaakceptowanego połączenia — "
                            "nadawanie zablokowane.")
                if session.transmitting.is_set():
                    session.set_ptt_transmitting(False)
                    return "Nadawanie: wyłączone"
                session.set_ptt_transmitting(True)
                return "Nadawanie: WŁĄCZONE"
            return f"Nieznana akcja: {action}"

    def send_message(self, text: str,
                     user_id: str | None = None) -> str:
        """Wiadomość tekstowa do friend+enabled; bez audio."""
        with self._lock:
            try:
                if user_id:
                    session = self.ensure_session(user_id)
                elif self.session is not None:
                    session = self.session
                else:
                    return ("Najpierw wybierz znajomego przyciskiem "
                            "💬 Napisz w książce adresowej.")
                session.send_chat_message(text)
            except (PermissionError, RuntimeError, ValueError) as exc:
                return str(exc)
            return f"Wysłano do {session.peer_user.display_name}."

    def rtt_input(self, text: str, newline: bool = False) -> str:
        """Pisanie na żywo z pola RTT w GUI: różnica względem
        poprzedniej zawartości pola idzie ramkami RTT (insert /
        backspace), Enter zamyka linię. Bramki sesji sprawdzają
        znajomego, akceptację, włączenie u obu stron i zgodę."""
        with self._lock:
            if self.session is None:
                return "RTT: brak sesji ze znajomym."
            session = self.session
            current = text or ""
            previous = self._rtt_last_input
            common = 0
            for a, b in zip(previous, current):
                if a != b:
                    break
                common += 1
            if len(previous) > common:
                if not session.send_rtt_backspace(
                        len(previous) - common):
                    return ("RTT nieaktywny: włącz RTT u siebie "
                            "i poczekaj, aż rozmówca włączy u siebie.")
            if len(current) > common:
                if not session.send_rtt_text(current[common:]):
                    return ("RTT nieaktywny: włącz RTT u siebie "
                            "i poczekaj, aż rozmówca włączy u siebie.")
            self._rtt_last_input = current
            if newline:
                session.send_rtt_newline()
                self._rtt_last_input = ""
                return "RTT: linia wysłana na żywo."
            return "RTT: znaki wysłane na żywo."

    def command(self, text: str) -> str:
        """Ta sama droga co wpisywane komendy w Communicator._control_loop,
        ale wynik wraca jako tekst do GUI zamiast print()."""
        with self._lock:
            parsed = parse_thought_command(text, self.book.users.values())
            if parsed is None:
                return (f"Nieznana komenda: {text.strip()!r}.\n"
                        + command_help_text())
            command = parsed.command
            if command == "book":
                self.book_mode.enter()
                if self.session is not None:
                    self.session.book_mode.enter()
                return "Książka adresowa otwarta (wyjdz = wyjście)."
            if command == "exit_book":
                self.book_mode.exit()
                if self.session is not None:
                    self.session.book_mode.exit()
                return "Wyszedłeś z książki adresowej."
            if command == "sender_consent":
                if parsed.argument == "on":
                    return self.set_sender_consent(True)
                if parsed.argument == "off":
                    return self.set_sender_consent(False)
                status = self.sender_consent.status()
                return ("Zgoda nadawcy: transmisje w tle "
                        + ("WŁĄCZONE" if status["automatic_enabled"]
                           else "wyłączone")
                        + f", kategorie: {status['categories'] or 'brak'}"
                        + ". Komendy: zgoda wlacz | zgoda wylacz.")
            if command in ("chatbot", "chatbot_ask"):
                if command == "chatbot_ask":
                    return self.ask_chatbot(parsed.text or "")
                if parsed.argument == "on":
                    return self.set_chatbot_enabled(True)
                if parsed.argument == "off":
                    return self.set_chatbot_enabled(False)
                status = self.chatbot.status()
                return (f"{CHATBOT_LABEL}: "
                        + ("włączony" if status["enabled"]
                           else "wyłączony")
                        + (f", backend {status['provider']} "
                           f"({status['model']})"
                           if status["available"]
                           else f", niedostępny: {status['reason']}")
                        + ". Komendy: chatbot wlacz | chatbot "
                          "wylacz | wiadomosc do chatbota <tekst>.")
            if command in ("rtt", "rtt_text"):
                if self.session is None:
                    return ("RTT: brak sesji — najpierw połącz się "
                            "ze znajomym.")
                if command == "rtt_text":
                    if self.session.send_rtt_text(parsed.text or ""):
                        self.session.send_rtt_newline()
                        return f"Ty (RTT na żywo): {parsed.text}"
                    return ("RTT nieaktywny: rtt wlacz u Ciebie "
                            "i u rozmówcy, w zaakceptowanym "
                            "połączeniu.")
                if parsed.argument == "on":
                    return self.action("rtt_on")
                if parsed.argument == "off":
                    return self.action("rtt_off")
                status = self.session.rtt_status()
                return ("RTT: u Ciebie "
                        + ("włączony" if status["local_enabled"]
                           else "wyłączony")
                        + ", u rozmówcy "
                        + ("włączony" if status["peer_enabled"]
                           else "wyłączony")
                        + ". Komendy: rtt wlacz | rtt wylacz | "
                          "rtt <tekst>.")
            hint = self.book_mode.blocked_hint(command)
            if hint:
                return hint
            if command in ("add_user", "remove_user", "add_network_id",
                           "set_dog_flag", "clear_dog_flag"):
                return self._book_command(parsed)
            if command == "c":
                if parsed.target_id == USER_NOONE:
                    return "noone: brak połączenia."
                if parsed.target_id == USER_ALL:
                    friends = self.book.friends()
                    if not friends:
                        return "Brak aktywnych znajomych."
                    msg = self.action("call", friends[0].id)
                    if self.session is not None:
                        self.session.call_queue = [u.id for u in friends[1:]]
                    return msg + " (kolejka: pozostali znajomi)"
                if parsed.target_id:
                    return self.action("call", parsed.target_id)
                return "Podaj, do kogo zadzwonić, np. zadzwon do bakita."
            if command == "a":
                return self.action("accept")
            if command == "r":
                return self.action("reject")
            if command == "e":
                return self.action("end")
            if command == "d":
                return self.action("dnd")
            if command == "text":
                return self.send_message(parsed.text or "",
                                         parsed.target_id)
            if command == "say":
                if self.session is None:
                    return "Brak sesji — najpierw połącz się ze znajomym."
                self.session.send_text_message(parsed.text or "")
                return "Wysłano wiadomość głosową/tekstową."
            if command == "thought":
                if self.session is None:
                    return ("Brak sesji — najpierw wybierz znajomego "
                            "przyciskiem Połącz albo 💬 Napisz.")
                try:
                    delivery = self.session.send_thought(
                        parsed.text or "")
                except (PermissionError, RuntimeError,
                        ValueError) as exc:
                    return str(exc)
                if delivery.status == "queued":
                    return ("Myśl czeka w kolejce na akceptację "
                            "połączenia; audio dopiero po odebraniu.")
                return "Myśl wypowiedziana rozmówcy."
            if command == "voice_channel":
                if self.session is None:
                    return "Brak sesji — najpierw połącz się ze znajomym."
                try:
                    if parsed.argument == "mute":
                        self.session.set_voice_channel_enabled(False)
                        return "Kanał głosu wyłączony/wyciszony."
                    if parsed.argument == "unmute":
                        self.session.set_voice_channel_enabled(True)
                        return "Kanał głosu włączony."
                    chosen = self.session.set_voice_channel(
                        parsed.argument or "")
                except ValueError as exc:
                    return str(exc)
                return f"Kanał głosu odbiorcy: {chosen}."
            if command == "":
                return self.action("ptt")
            if command == "q":
                return "GUI zamyka się przez Ctrl+C w Termuxie."
            return command_help_text()

    def _book_command(self, parsed) -> str:
        from communicator import UserProfile
        try:
            if parsed.command == "add_user":
                user = self.book.add_user(UserProfile(
                    id=parsed.target_id or "",
                    display_name=parsed.text or parsed.target_id or "",
                    relation=Relation(parsed.argument or "acquaintance")))
                self._save()
                return f"Dodano {user.display_name} ({user.id})."
            if parsed.command == "remove_user":
                user = self.book.remove_user(parsed.target_id or "")
                self._save()
                return f"Usunięto {user.display_name} ({user.id})."
            if parsed.command == "add_network_id":
                user = self.book.set_network_id(
                    parsed.target_id or "", parsed.text or "")
                self._save()
                return f"Adres sieciowy {user.id}: {user.network_id}"
            if parsed.command == "set_dog_flag":
                user = self.book.set_dog_flag(
                    parsed.target_id or "", True,
                    alert_distance_m=(float(parsed.argument)
                                      if parsed.argument else None))
                self._save()
                return f"🐕 Oznaczono: {user.display_name} ({user.id})."
            if parsed.command == "clear_dog_flag":
                user = self.book.set_dog_flag(parsed.target_id or "", False)
                self._save()
                return f"Zdjęto flagę psów: {user.display_name} ({user.id})."
        except (PermissionError, ValueError) as exc:
            return str(exc)
        return "Nieznana komenda książki."

    def _save(self) -> None:
        if self.book_path:
            self.book.save(self.book_path)

    def state(self, message: str | None = None) -> dict:
        with self._lock:
            session = self.session
            webrtc = (session.webrtc_status() if session else
                      {"transport": "off", "state": "idle"})
            call_state = (session.call.state.value if session
                          else CallState.IDLE.value)
            if session is None:
                status = (f"Ja: {self.book.self_user.display_name}. "
                          "Brak sesji — wybierz znajomego. "
                          + self.audio_note)
            elif call_state == "ringing":
                status = (f"🔔 Dzwoni {session.peer_user.display_name} "
                          f"({session.peer_user.id}) — odbierz albo odrzuć.")
            elif call_state == "calling":
                status = f"Dzwonię do {session.peer_user.display_name}…"
            elif call_state == "connected":
                status = (f"Połączono z {session.peer_user.display_name}. "
                          + self.audio_note)
            else:
                status = (f"Rozmówca: {session.peer_user.display_name}. "
                          f"Stan: {session.call.availability.label_pl}. "
                          + self.audio_note)
            users = [{
                "id": u.id,
                "display_name": u.display_name,
                "relation": u.relation.value,
                "relation_label": u.relation.label_pl,
                "enabled": u.enabled,
                "dog_flag": u.dog_flag,
                "can_connect": u.can_connect,
            } for u in self.book.users.values()
                if u.relation is not Relation.SELF]
            return {
                "status_text": status,
                "call_state": call_state,
                "dnd": self.dnd,
                "transmitting": bool(session
                                     and session.transmitting.is_set()),
                "audio_allowed": bool(session
                                      and session.call.audio_allowed),
                "webrtc": webrtc,
                "audio_settings": {
                    "mic_gain": self.mic_gain,
                    "output_volume": self.output_volume,
                    "vad_threshold": (session.config.vad_threshold if self.vad_threshold is None and session else (self.vad_threshold or 0.0)),
                },
                "audio_io": {
                    "microphone": bool(session and self._mic_last_callback
                                       and time.monotonic() - self._mic_last_callback < 2.0),
                    "sending": bool(session and session.call.audio_allowed
                                    and session.webrtc is not None
                                    and (webrtc.get("packets_sent") or 0) > 0),
                    "receiving": bool(session and session.call.audio_allowed
                                      and session.webrtc is not None
                                      and (webrtc.get("packets_received") or 0) > 0),
                    "playback": bool(session and self._playback_last_write
                                     and time.monotonic() - self._playback_last_write < 2.0),
                    "ptt": bool(session and session.transmitting.is_set()),
                },
                "voice_delivery": (
                    {"channel": session.voice_router.preferred,
                     "enabled": session.voice_router.channel(
                         session.voice_router.preferred).enabled,
                     "available": session.voice_router.channel(
                         session.voice_router.preferred).available,
                     "thoughts_queued":
                         session.thought_pipeline.pending}
                    if session else None),
                "tts": (
                    {"choice": session.tts_choice,
                     "piper_available":
                         session.piper_tts.available}
                    if session else None),
                "book_mode": self.book_mode.in_book,
                "sender_consent": self.sender_consent.status(),
                "chatbot": self.chatbot.status(),
                "rtt": (session.rtt_status() if session else
                        {"local_enabled": False,
                         "peer_enabled": False, "active": False,
                         "current": "", "own_current": "",
                         "history": [], "own_history": [],
                         "connected": False}),
                "peer": ({"id": session.peer_user.id,
                          "display_name":
                              session.peer_user.display_name}
                         if session else None),
                "messages": (session.chat_history()
                             if session else []),
                "users": users,
                "message": message,
            }


def make_handler(backend: GuiBackend):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # cisza w Termuxie
            pass

        def _send(self, code, body, content_type):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, PAGE, "text/html; charset=utf-8")
            elif self.path in ("/icon.png", "/favicon.ico"):
                icon = pathlib.Path(__file__).with_name("assets") / "icon.png"
                if icon.exists():
                    data = icon.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                else:
                    self._send(404, "{}", "application/json")
            elif self.path == "/telemetry.js":
                module = (pathlib.Path(__file__).with_name("js")
                          / "telemetry.js")
                if module.exists():
                    self._send(200, module.read_bytes(),
                               "text/javascript; charset=utf-8")
                else:
                    self._send(404, "{}", "application/json")
            elif self.path == "/api/state":
                self._send(200, json.dumps(backend.state()),
                           "application/json; charset=utf-8")
            else:
                self._send(404, "{}", "application/json")

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError):
                self._send(400, json.dumps({"message": "Zły JSON."}),
                           "application/json; charset=utf-8")
                return
            if self.path == "/api/action":
                message = backend.action(payload.get("action", ""),
                                         payload.get("user_id"))
            elif self.path == "/api/message":
                message = backend.send_message(payload.get("text", ""),
                                               payload.get("user_id"))
            elif self.path == "/api/rtt":
                message = backend.rtt_input(
                    payload.get("text", ""),
                    newline=bool(payload.get("newline")))
            elif self.path == "/api/command":
                message = backend.command(payload.get("text", ""))
            elif self.path == "/api/settings":
                message = backend.set_audio_settings(payload)
            else:
                self._send(404, "{}", "application/json")
                return
            self._send(200, json.dumps(backend.state(message)),
                       "application/json; charset=utf-8")

    return Handler


def serve(backend: GuiBackend, host: str = "127.0.0.1",
          port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(backend))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="GUI komunikatora (lokalny serwer HTTP, stdlib).")
    parser.add_argument("--address-book", default="address_book.json")
    parser.add_argument("--port", type=int, default=8765,
                        help="port GUI na 127.0.0.1 (domyślnie 8765)")
    parser.add_argument("--listen-port", type=int, default=5005,
                        help="port UDP sesji komunikatora")
    parser.add_argument("--user",
                        help="id znajomego: utwórz sesję od razu "
                             "(np. żeby odbierać połączenia)")
    parser.add_argument("--passphrase",
                        help="hasło ogólne; lepiej passphrase_env w książce")
    parser.add_argument("--dnd", action="store_true")
    parser.add_argument("--zgoda-automatyczna", action="store_true",
                        help="świadomie włącz transmisje automatyczne/"
                             "w tle nadawcy (domyślnie wyłączone; "
                             "przycisk/komenda zgoda wlacz/wylacz)")
    parser.add_argument("--telemetry", action="store_true",
                        help="włącz telemetrię OpenTelemetry "
                             "(domyślnie wyłączona; strona GUI: "
                             "?telemetry=1)")
    parser.add_argument("--telemetry-exporter",
                        choices=["console", "otlp"], default=None,
                        help="eksporter telemetrii: console albo otlp")
    parser.add_argument("--telemetry-endpoint",
                        help="endpoint OTLP podany przez Ciebie")
    parser.add_argument("--chatbot-provider",
                        choices=["deepseek", "openai", "ollama"],
                        default=None,
                        help="dostawca chatbota (bot, nie człowiek; "
                             "domyślnie wyłączony, włącza komenda "
                             "chatbot wlacz): deepseek "
                             "(DEEPSEEK_API_KEY), openai (inny "
                             "endpoint zgodny z OpenAI, "
                             "OPENAI_API_KEY) albo ollama "
                             "(lokalnie, offline); klucz tylko "
                             "ze zmiennej środowiskowej")
    parser.add_argument("--chatbot-model", default=None,
                        help="model chatbota, np. deepseek-chat "
                             "(domyślnie) albo nazwa modelu Ollama")
    parser.add_argument("--tts", choices=["auto", "piper", "system"],
                        default=None,
                        help="backend syntezy myśli/powiedz: auto "
                             "(Piper-klon -> Fish -> system), "
                             "piper albo system")
    parser.add_argument("--piper-backend",
                        choices=["auto", "piper", "sherpa"],
                        default=None,
                        help="binarny backend Pipera: auto, piper "
                             "albo sherpa (sherpa-onnx, Android/"
                             "Termux); tez COMMUNICATOR_PIPER_BACKEND")
    parser.add_argument("--piper-bin",
                        help="ścieżka binarki piper")
    parser.add_argument("--piper-model",
                        help="ścieżka prywatnego modelu "
                             "sklonowanego głosu Pipera .onnx")
    args = parser.parse_args(argv)

    import os
    if args.chatbot_provider:
        os.environ["COMMUNICATOR_CHATBOT_PROVIDER"] = \
            args.chatbot_provider
    if args.chatbot_model:
        os.environ["COMMUNICATOR_CHATBOT_MODEL"] = args.chatbot_model
    book_path = Path(args.address_book)
    book = AddressBook.load(book_path)
    telemetry = configure_telemetry(
        enabled=True if args.telemetry else None,
        exporter=args.telemetry_exporter,
        endpoint=args.telemetry_endpoint)
    if telemetry.enabled:
        print(f"Telemetria: {telemetry.reason}.")
    from piper_tts import PiperTTS
    backend = GuiBackend(
        book, book_path=book_path, passphrase=args.passphrase,
        listen_port=args.listen_port, dnd=args.dnd,
        telemetry=telemetry, tts=args.tts,
        sender_consent=SenderConsentGate(
            automatic_enabled=args.zgoda_automatyczna),
        piper_tts=PiperTTS.from_env(binary=args.piper_bin,
                                    model=args.piper_model,
                                    backend=args.piper_backend)
        if (args.piper_bin or args.piper_model
                or args.piper_backend) else None)
    if args.user:
        backend.ensure_session(args.user)
    server = serve(backend, port=args.port)
    print(f"GUI: http://127.0.0.1:{args.port}  (Ctrl+C kończy)")
    print("Otwórz ten adres w przeglądarce telefonu.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if backend.session is not None:
            backend.session.stop_event.set()
            backend.session.sock.close()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
