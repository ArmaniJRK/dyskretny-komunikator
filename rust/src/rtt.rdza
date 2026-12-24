//! RTT — Real-Time Text, tekst na żywo znak po znaku.
//! Odpowiednik `rtt.py` z Pythona.
//!
//! Jak opcja połączeń RTT w telefonie: podczas zaakceptowanego
//! połączenia ze znajomym znaki pojawiają się u odbiorcy
//! w trakcie pisania, nie dopiero po wysłaniu całej
//! wiadomości. Wzorcem jest RFC 4103 (RTP payload for text
//! conversation), ale to własna implementacja w protokole
//! komunikatora (ramki kontrolne sesji,
//! `ControlMessage::Rtt` / `ControlMessage::RttState`), NIE
//! zgodność z operatorem komórkowym ani z systemowym RTT
//! telefonu. Chatbot RTT nie dotyczy: bot odpowiada
//! całościowo i zawsze jest oznaczony jako bot, nie człowiek.
//!
//! Reguły (egzekwuje sesja, `session.rs`): tylko znajomy
//! (friend+enabled), nic przed akceptacją połączenia,
//! domyślnie wyłączony u obu stron; jawne włączenie komendą
//! `rtt wlacz` jest zgodą nadawcy na ten strumień
//! (`TransmissionKind::ExplicitRtt`) do wyłączenia,
//! rozłączenia albo `zgoda wylacz`. Automatyczny RTT w tle
//! nie istnieje. Odbiorca i nadawca wyłączają RTT w każdej
//! chwili (`rtt wylacz` wysyła `rtt_state off`, druga strona
//! przestaje wysyłać); wyłączenie lokalne czyści bieżący
//! tekst, historię i bufory. Historia żyje tylko w sesji.
//!
//! Ramki mają numer sekwencji od 0; odbiorca odtwarza
//! kolejność buforem, odrzuca duplikaty, a gdy bufor
//! przekroczy [`RTT_REORDER_WINDOW`] ramek przy luce,
//! przeskakuje do najstarszej ramki z bufora, żeby tekst nie
//! stanął na zawsze na zgubionym pakiecie. Operacje: insert
//! (tekst), backspace (liczba znaków), newline (zamknięcie
//! linii do historii sesji), clear (wyczyszczenie bieżącej
//! linii). Limity: chunk maks. 32 znaki, bieżąca linia maks.
//! 1000 znaków, historia maks. 100 linii, tempo wysyłki maks.
//! 100 znaków na sekundę wg zegara sesji.

use std::collections::BTreeMap;
use std::fmt;
use std::str::FromStr;

/// Maks. znaków w jednej ramce insert.
pub const RTT_MAX_CHUNK_CHARS: usize = 32;
/// Maks. długość bieżącej linii.
pub const RTT_MAX_LINE_CHARS: usize = 1000;
/// Historia tylko w sesji: maks. linii.
pub const RTT_MAX_HISTORY_LINES: usize = 100;
/// Limit tempa wysyłki (znaki insert na sekundę).
pub const RTT_MAX_CHARS_PER_SECOND: usize = 100;
/// Bufor kolejności: powyżej tylu ramek przy luce odbiorca
/// przeskakuje do najstarszej ramki z bufora.
pub const RTT_REORDER_WINDOW: usize = 32;

/// Operacja ramki RTT (jak `RTT_OP_*` w `rtt.py`).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RttOp {
    Insert,
    Backspace,
    Newline,
    Clear,
}

impl RttOp {
    /// Nazwa operacji jak w Pythonie (`insert` itd.).
    pub fn as_str(self) -> &'static str {
        match self {
            RttOp::Insert => "insert",
            RttOp::Backspace => "backspace",
            RttOp::Newline => "newline",
            RttOp::Clear => "clear",
        }
    }
}

impl fmt::Display for RttOp {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.as_str())
    }
}

impl FromStr for RttOp {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, Self::Err> {
        match text {
            "insert" => Ok(RttOp::Insert),
            "backspace" => Ok(RttOp::Backspace),
            "newline" => Ok(RttOp::Newline),
            "clear" => Ok(RttOp::Clear),
            other => Err(format!("Nieznana operacja RTT: {other:?}.")),
        }
    }
}

/// Jedna ramka RTT w protokole sesji (jak `RttFrame`
/// w `rtt.py`, dodatkowo z `call_id` połączenia).
///
/// W transporcie (`ControlMessage::Rtt { call_id, seq, op,
/// text }`) liczba znaków backspace jest kodowana w polu
/// `text` jako liczba dziesiętna (np. `"3"`), bo ramka
/// kontrolna ma tylko te cztery pola; konwersje są
/// w `transport.rs`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RttFrame {
    pub call_id: String,
    pub seq: u64,
    pub op: RttOp,
    /// Tekst operacji insert (maks. [`RTT_MAX_CHUNK_CHARS`]
    /// znaków); dla pozostałych operacji pusty.
    pub text: String,
    /// Liczba znaków operacji backspace; dla pozostałych 0.
    pub count: usize,
}

impl RttFrame {
    pub fn insert(call_id: &str, seq: u64, text: &str) -> Self {
        RttFrame {
            call_id: call_id.to_string(),
            seq,
            op: RttOp::Insert,
            text: text.chars().take(RTT_MAX_CHUNK_CHARS).collect(),
            count: 0,
        }
    }

    pub fn backspace(call_id: &str, seq: u64, count: usize) -> Self {
        RttFrame {
            call_id: call_id.to_string(),
            seq,
            op: RttOp::Backspace,
            text: String::new(),
            count: count.min(RTT_MAX_LINE_CHARS),
        }
    }

    pub fn newline(call_id: &str, seq: u64) -> Self {
        RttFrame {
            call_id: call_id.to_string(),
            seq,
            op: RttOp::Newline,
            text: String::new(),
            count: 0,
        }
    }

    pub fn clear(call_id: &str, seq: u64) -> Self {
        RttFrame {
            call_id: call_id.to_string(),
            seq,
            op: RttOp::Clear,
            text: String::new(),
            count: 0,
        }
    }
}

/// Stan RTT do wyświetlenia po stronie odbiorcy: bieżąca
/// linia rozmówcy i historia sesji (jak `RttSnapshot`
/// w `rtt.py`).
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct RttSnapshot {
    pub current: String,
    pub history: Vec<String>,
}

/// Status kanału RTT (jak `RttChannel.status()` w `rtt.py`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RttStatus {
    pub local_enabled: bool,
    pub peer_enabled: bool,
    /// Oba końce włączone; wysyłka wymaga dodatkowo
    /// zaakceptowanego połączenia (sprawdza sesja).
    pub active: bool,
    /// Bieżąca linia rozmówcy (odbierana na żywo).
    pub current: String,
    /// Własna bieżąca linia (wysyłana na żywo).
    pub own_current: String,
    /// Linie rozmówcy zamknięte newline; tylko w sesji.
    pub history: Vec<String>,
    /// Własne linie zamknięte newline; tylko w sesji.
    pub own_history: Vec<String>,
}

/// Kanał RTT jednej sesji 1:1, strona lokalnego użytkownika
/// (jak `RttChannel` w `rtt.py`).
///
/// `local_enabled` ustawia tylko właściciel lokalny komendą
/// `rtt wlacz/wylacz`; `peer_enabled` to stan zgłoszony przez
/// rozmówcę ramką `rtt_state`. Wysyłka wymaga obu oraz
/// zaakceptowanego połączenia (sprawdza sesja). Wyłączenie
/// lokalne czyści bieżący tekst, historię i bufory;
/// numeracja ramek biegnie dalej do resetu sesji
/// (rozłączenie / `zgoda wylacz`), który zeruje też seq.
#[derive(Debug, Clone, Default)]
pub struct RttChannel {
    local_enabled: bool,
    peer_enabled: bool,
    next_seq: u64,
    expected_seq: u64,
    buffer: BTreeMap<u64, RttFrame>,
    own_current: String,
    peer_current: String,
    history: Vec<String>,
    own_history: Vec<String>,
    rate_window_start: f64,
    rate_chars: usize,
}

impl RttChannel {
    pub fn new() -> Self {
        RttChannel::default()
    }

    pub fn local_enabled(&self) -> bool {
        self.local_enabled
    }

    pub fn peer_enabled(&self) -> bool {
        self.peer_enabled
    }

    /// Czy oba końce włączyły RTT (sesja dokłada warunek
    /// zaakceptowanego połączenia i znajomego).
    pub fn can_send(&self) -> bool {
        self.local_enabled && self.peer_enabled
    }

    /// Lokalne włączenie/wyłączenie (`rtt wlacz/wylacz`).
    /// Wyłączenie czyści bieżący tekst (własny i rozmówcy),
    /// historię i bufory; stan rozmówcy i numeracja ramek
    /// zostają, więc ponowne włączenie w tym samym
    /// połączeniu wznawia strumień tylko jawną komendą.
    pub fn set_local_enabled(&mut self, enabled: bool) {
        self.local_enabled = enabled;
        if !enabled {
            self.clear_text();
        }
    }

    /// Stan RTT zgłoszony przez rozmówcę (`rtt_state`).
    /// Wyłączenie przez rozmówcę: jego bieżąca linia znika
    /// i bufor kolejności jest czyszczony, historia sesji
    /// zostaje do rozłączenia, a numeracja jego ramek
    /// biegnie dalej po ponownym włączeniu. Wysyłka do
    /// niego jest zablokowana, dopóki nie włączy z powrotem.
    pub fn set_peer_enabled(&mut self, enabled: bool) {
        self.peer_enabled = enabled;
        if !enabled {
            self.peer_current.clear();
            self.buffer.clear();
        }
    }

    /// Rozłączenie / `zgoda wylacz`: RTT gaśnie po obu
    /// stronach lokalnie, historia znika, numeracja ramek
    /// wraca do 0. Bez cichego wznowienia: następne
    /// połączenie wymaga ponownego `rtt wlacz` u obu stron.
    pub fn reset(&mut self) {
        self.local_enabled = false;
        self.peer_enabled = false;
        self.clear_text();
        self.next_seq = 0;
        self.expected_seq = 0;
    }

    fn clear_text(&mut self) {
        self.own_current.clear();
        self.peer_current.clear();
        self.history.clear();
        self.own_history.clear();
        self.buffer.clear();
        self.rate_chars = 0;
    }

    pub fn status(&self) -> RttStatus {
        RttStatus {
            local_enabled: self.local_enabled,
            peer_enabled: self.peer_enabled,
            active: self.can_send(),
            current: self.peer_current.clone(),
            own_current: self.own_current.clone(),
            history: self.history.clone(),
            own_history: self.own_history.clone(),
        }
    }

    /// Snapshot odbieranego tekstu na żywo (bieżąca linia
    /// rozmówcy + historia sesji).
    pub fn snapshot(&self) -> RttSnapshot {
        RttSnapshot {
            current: self.peer_current.clone(),
            history: self.history.clone(),
        }
    }

    fn check_rate(
        &mut self,
        chars: usize,
        now: f64,
    ) -> Result<(), String> {
        if now - self.rate_window_start >= 1.0 {
            self.rate_window_start = now;
            self.rate_chars = 0;
        }
        if self.rate_chars + chars > RTT_MAX_CHARS_PER_SECOND {
            return Err(format!(
                "RTT: przekroczony limit tempa \
                 ({RTT_MAX_CHARS_PER_SECOND} znaków/s), \
                 nic nie wysłano."
            ));
        }
        self.rate_chars += chars;
        Ok(())
    }

    /// Ramki insert dla tekstu pisanego na żywo (chunki maks.
    /// [`RTT_MAX_CHUNK_CHARS`] znaków). Całe wywołanie jest
    /// odrzucane (nic nie wychodzi), gdy tekst przekroczyłby
    /// limit bieżącej linii albo limit tempa wg zegara sesji
    /// `now`. Pusty tekst daje zero ramek.
    pub fn make_insert_frames(
        &mut self,
        call_id: &str,
        text: &str,
        now: f64,
    ) -> Result<Vec<RttFrame>, String> {
        let chars: Vec<char> = text.chars().collect();
        if chars.is_empty() {
            return Ok(Vec::new());
        }
        if self.own_current.chars().count() + chars.len()
            > RTT_MAX_LINE_CHARS
        {
            return Err(format!(
                "RTT: bieżąca linia maks. {RTT_MAX_LINE_CHARS} \
                 znaków, nic nie wysłano."
            ));
        }
        self.check_rate(chars.len(), now)?;
        let mut frames = Vec::new();
        for chunk in chars.chunks(RTT_MAX_CHUNK_CHARS) {
            let chunk: String = chunk.iter().collect();
            frames.push(RttFrame::insert(
                call_id,
                self.next_seq,
                &chunk,
            ));
            self.next_seq += 1;
            self.own_current.push_str(&chunk);
        }
        Ok(frames)
    }

    /// Ramka backspace; liczba znaków jest przycinana do
    /// długości własnej bieżącej linii.
    pub fn make_backspace_frame(
        &mut self,
        call_id: &str,
        count: usize,
    ) -> RttFrame {
        let count = count.min(self.own_current.chars().count());
        let frame =
            RttFrame::backspace(call_id, self.next_seq, count);
        self.next_seq += 1;
        for _ in 0..count {
            self.own_current.pop();
        }
        frame
    }

    /// Ramka newline: zamyka własną bieżącą linię do historii
    /// sesji (pusta linia nie trafia do historii).
    pub fn make_newline_frame(
        &mut self,
        call_id: &str,
    ) -> RttFrame {
        let frame = RttFrame::newline(call_id, self.next_seq);
        self.next_seq += 1;
        if !self.own_current.is_empty() {
            self.own_history
                .push(std::mem::take(&mut self.own_current));
            trim_history(&mut self.own_history);
        }
        frame
    }

    /// Ramka clear: czyści własną bieżącą linię (historia
    /// sesji zostaje do rozłączenia/wyłączenia).
    pub fn make_clear_frame(&mut self, call_id: &str) -> RttFrame {
        let frame = RttFrame::clear(call_id, self.next_seq);
        self.next_seq += 1;
        self.own_current.clear();
        frame
    }

    /// Przyjmuje ramkę rozmówcy. Zwraca snapshot po
    /// zastosowaniu wszystkich ramek, które dało się ułożyć
    /// w kolejności, wraz z długościami tekstu zastosowanych
    /// ramek (do telemetrii `rtt.frame` bez treści), albo
    /// `None` dla duplikatu / ramki czekającej na brakującą.
    /// Wywołujący (sesja) sprawdza wcześniej: znajomy,
    /// akceptacja połączenia i `local_enabled`.
    pub fn apply_frame(
        &mut self,
        frame: RttFrame,
    ) -> Option<(RttSnapshot, Vec<usize>)> {
        if frame.seq < self.expected_seq
            || self.buffer.contains_key(&frame.seq)
        {
            return None; // duplikat / już zastosowana
        }
        self.buffer.insert(frame.seq, frame);
        let mut applied_lengths = Vec::new();
        self.drain_buffer(&mut applied_lengths);
        if applied_lengths.is_empty()
            && self.buffer.len() > RTT_REORDER_WINDOW
        {
            // Duża luka: przeskok do najstarszej ramki, żeby
            // tekst nie stanął na zawsze na zgubionym pakiecie.
            if let Some(oldest) = self.buffer.keys().next().copied()
            {
                self.expected_seq = oldest;
                self.drain_buffer(&mut applied_lengths);
            }
        }
        if applied_lengths.is_empty() {
            return None;
        }
        Some((self.snapshot(), applied_lengths))
    }

    fn drain_buffer(&mut self, applied_lengths: &mut Vec<usize>) {
        while let Some(frame) = self.buffer.remove(&self.expected_seq)
        {
            applied_lengths.push(match frame.op {
                RttOp::Insert => frame
                    .text
                    .chars()
                    .take(RTT_MAX_CHUNK_CHARS)
                    .count(),
                RttOp::Backspace => frame.count,
                RttOp::Newline | RttOp::Clear => 0,
            });
            self.apply_locked(&frame);
            self.expected_seq += 1;
        }
    }

    fn apply_locked(&mut self, frame: &RttFrame) {
        match frame.op {
            RttOp::Insert => {
                let room = RTT_MAX_LINE_CHARS
                    .saturating_sub(self.peer_current.chars().count());
                if room > 0 {
                    self.peer_current.extend(
                        frame
                            .text
                            .chars()
                            .take(RTT_MAX_CHUNK_CHARS)
                            .take(room),
                    );
                }
            }
            RttOp::Backspace => {
                let count = frame
                    .count
                    .min(self.peer_current.chars().count());
                for _ in 0..count {
                    self.peer_current.pop();
                }
            }
            RttOp::Newline => {
                if !self.peer_current.is_empty() {
                    self.history
                        .push(std::mem::take(&mut self.peer_current));
                    trim_history(&mut self.history);
                }
            }
            RttOp::Clear => {
                self.peer_current.clear();
            }
        }
    }
}

fn trim_history(history: &mut Vec<String>) {
    if history.len() > RTT_MAX_HISTORY_LINES {
        let excess = history.len() - RTT_MAX_HISTORY_LINES;
        history.drain(..excess);
    }
}
