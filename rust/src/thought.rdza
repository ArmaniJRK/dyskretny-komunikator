//! Przepływ „myśl -> tekst -> głos nadawcy -> połączenie”.
//! Odpowiednik thought_voice.py.
//!
//! Uczciwie: prototyp nie czyta myśli. Źródło myśli oddaje gotowy
//! tekst (wpisany, z pliku albo w przyszłości z zewnętrznego
//! urządzenia, np. BCI); prawdziwe źródło myśli nie istnieje
//! w tym kodzie.

use std::collections::VecDeque;
use std::fmt;
use std::path::PathBuf;

pub const MAX_THOUGHT_CHARS: usize = 1000;
pub const THOUGHT_QUEUE_LIMIT: usize = 20;
pub const THOUGHT_QUEUE_TIMEOUT_SECONDS: f64 = 120.0;

pub fn validate_thought_text(text: &str) -> Result<String, String> {
    let cleaned = text.trim().to_string();
    if cleaned.is_empty() {
        return Err("Pusta myśl: brak tekstu do wypowiedzenia.".to_string());
    }
    if cleaned.chars().count() > MAX_THOUGHT_CHARS {
        return Err(format!(
            "Myśl za długa (maks. {MAX_THOUGHT_CHARS} znaków)."
        ));
    }
    Ok(cleaned)
}

/// Źródło myśli oddające gotowy tekst, jedna myśl na poll().
pub trait ThoughtSource {
    fn name(&self) -> &'static str;
    fn poll(&mut self) -> Option<String>;
}

/// Myśli wpisywane ręcznie (komenda mysl <tekst>).
#[derive(Default)]
pub struct TypedThoughtSource {
    queue: VecDeque<String>,
}

impl TypedThoughtSource {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn submit(&mut self, text: &str) -> Result<String, String> {
        let cleaned = validate_thought_text(text)?;
        self.queue.push_back(cleaned.clone());
        Ok(cleaned)
    }
}

impl ThoughtSource for TypedThoughtSource {
    fn name(&self) -> &'static str {
        "typed"
    }
    fn poll(&mut self) -> Option<String> {
        self.queue.pop_front()
    }
}

/// Myśli z pliku tekstowego: jedna myśl na linię, tylko dopisane.
pub struct FileThoughtSource {
    path: PathBuf,
    offset: u64,
    pending: VecDeque<String>,
}

impl FileThoughtSource {
    pub fn new(path: PathBuf) -> Self {
        FileThoughtSource {
            path,
            offset: 0,
            pending: VecDeque::new(),
        }
    }

    fn read_new_lines(&mut self) {
        use std::io::{Read, Seek, SeekFrom};
        let Ok(mut file) = std::fs::File::open(&self.path) else {
            return;
        };
        let Ok(meta) = file.metadata() else { return };
        if meta.len() < self.offset {
            self.offset = 0;
        }
        if meta.len() == self.offset {
            return;
        }
        if file.seek(SeekFrom::Start(self.offset)).is_err() {
            return;
        }
        let mut chunk = String::new();
        if file.read_to_string(&mut chunk).is_err() {
            return;
        }
        self.offset = meta.len();
        for line in chunk.lines() {
            let cleaned = line.trim();
            if !cleaned.is_empty() {
                self.pending.push_back(cleaned.to_string());
            }
        }
    }
}

impl ThoughtSource for FileThoughtSource {
    fn name(&self) -> &'static str {
        "file"
    }
    fn poll(&mut self) -> Option<String> {
        if self.pending.is_empty() {
            self.read_new_lines();
        }
        self.pending.pop_front()
    }
}

/// Miejsce na przyszłe zewnętrzne źródło myśli (np. BCI).
/// Bez callbacka źródło jest niedostępne i mówi o tym wprost.
pub struct ExternalThoughtSource {
    callback: Option<Box<dyn FnMut() -> Option<String>>>,
}

impl ExternalThoughtSource {
    pub fn new(
        callback: Option<Box<dyn FnMut() -> Option<String>>>,
    ) -> Self {
        ExternalThoughtSource { callback }
    }

    pub fn available(&self) -> bool {
        self.callback.is_some()
    }

    pub fn poll_result(&mut self) -> Result<Option<String>, String> {
        match &mut self.callback {
            None => Err(
                "Brak podłączonego zewnętrznego źródła myśli: prototyp \
                 nie czyta myśli, odbiera tylko tekst z wpisanego, \
                 plikowego albo podłączonego źródła."
                    .to_string(),
            ),
            Some(callback) => match callback() {
                Some(text) => Ok(Some(validate_thought_text(&text)?)),
                None => Ok(None),
            },
        }
    }
}

impl ThoughtSource for ExternalThoughtSource {
    fn name(&self) -> &'static str {
        "external"
    }
    fn poll(&mut self) -> Option<String> {
        self.poll_result().ok().flatten()
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ThoughtDelivery {
    pub status: &'static str, // queued / sent / expired / cleared
    pub text: String,
    pub peer_id: String,
    pub mode: Option<&'static str>, // cloned_voice / system_tts / text
    pub reason: Option<String>,
}

impl fmt::Display for ThoughtDelivery {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.status, self.text)
    }
}

#[derive(Debug, Clone)]
struct QueuedThought {
    text: String,
    peer_id: String,
    deadline: f64,
    /// Jednorazowa zgoda nadawcy z jawnej komendy `mysl`:
    /// wypowiedzenie tej myśli po akceptacji odbiorcy jest
    /// dokończeniem tej samej jawnej transmisji. Myśl
    /// zgłoszona bez jawnej komendy (źródło w tle) ma tu
    /// `false` i jej wysyłka z kolejki jest transmisją
    /// automatyczną — wymaga `zgoda wlacz` (patrz
    /// `sender_consent.rs`).
    explicit_consent: bool,
}

/// Kolejka myśli przed akceptacją: limit i timeout, brak
/// dostarczenia przed akceptacją, odmowa dla nie-znajomego.
/// Każda myśl w kolejce pamięta, czy niesie jednorazową
/// zgodę z jawnej komendy `mysl` (bramka zgody nadawcy).
pub struct ThoughtQueue {
    queue: VecDeque<QueuedThought>,
    pub max_queue: usize,
    pub timeout_seconds: f64,
}

impl Default for ThoughtQueue {
    fn default() -> Self {
        ThoughtQueue {
            queue: VecDeque::new(),
            max_queue: THOUGHT_QUEUE_LIMIT,
            timeout_seconds: THOUGHT_QUEUE_TIMEOUT_SECONDS,
        }
    }
}

impl ThoughtQueue {
    pub fn with_limits(max_queue: usize, timeout_seconds: f64) -> Self {
        ThoughtQueue {
            queue: VecDeque::new(),
            max_queue,
            timeout_seconds,
        }
    }

    pub fn pending(&self) -> usize {
        self.queue.len()
    }

    /// Zgłoszenie myśli bez jawnej komendy użytkownika
    /// (np. źródło w tle): myśl w kolejce nie niesie zgody
    /// nadawcy, więc jej późniejsza wysyłka z kolejki jest
    /// transmisją automatyczną i wymaga `zgoda wlacz`.
    pub fn submit<F>(
        &mut self,
        text: &str,
        peer_id: &str,
        can_connect: bool,
        audio_allowed: bool,
        now: f64,
        deliver: &mut F,
    ) -> Result<ThoughtDelivery, String>
    where
        F: FnMut(&str) -> &'static str,
    {
        self.submit_with_consent(
            text,
            peer_id,
            can_connect,
            audio_allowed,
            now,
            false,
            deliver,
        )
    }

    /// Zgłoszenie myśli z jawnej komendy `mysl`: komenda
    /// jest zgodą nadawcy na tę jedną transmisję, więc myśl
    /// w kolejce niesie jednorazową zgodę i po akceptacji
    /// odbiorcy może zostać wypowiedziana także przy
    /// wyłączonych transmisjach automatycznych.
    pub fn submit_with_explicit_consent<F>(
        &mut self,
        text: &str,
        peer_id: &str,
        can_connect: bool,
        audio_allowed: bool,
        now: f64,
        deliver: &mut F,
    ) -> Result<ThoughtDelivery, String>
    where
        F: FnMut(&str) -> &'static str,
    {
        self.submit_with_consent(
            text,
            peer_id,
            can_connect,
            audio_allowed,
            now,
            true,
            deliver,
        )
    }

    fn submit_with_consent<F>(
        &mut self,
        text: &str,
        peer_id: &str,
        can_connect: bool,
        audio_allowed: bool,
        now: f64,
        explicit_consent: bool,
        deliver: &mut F,
    ) -> Result<ThoughtDelivery, String>
    where
        F: FnMut(&str) -> &'static str,
    {
        let cleaned = validate_thought_text(text)?;
        if !can_connect {
            return Err(format!(
                "Brak połączenia z {peer_id}: myśl może pójść tylko do \
                 aktywnego znajomego (friend+enabled) z książki."
            ));
        }
        self.expire(now);
        if audio_allowed {
            let mode = deliver(&cleaned);
            return Ok(ThoughtDelivery {
                status: "sent",
                text: cleaned,
                peer_id: peer_id.to_string(),
                mode: Some(mode),
                reason: None,
            });
        }
        if self.queue.len() >= self.max_queue {
            return Err(format!(
                "Kolejka myśli pełna (limit {}); poczekaj na akceptację \
                 połączenia albo rozłącz.",
                self.max_queue
            ));
        }
        self.queue.push_back(QueuedThought {
            text: cleaned.clone(),
            peer_id: peer_id.to_string(),
            deadline: now + self.timeout_seconds,
            explicit_consent,
        });
        Ok(ThoughtDelivery {
            status: "queued",
            text: cleaned,
            peer_id: peer_id.to_string(),
            mode: None,
            reason: Some("czeka na akceptację połączenia".to_string()),
        })
    }

    /// Po akceptacji wypowiada kolejkę po kolei; przed nią nic.
    /// To bezpośrednie wywołanie właściciela kolejki, bez
    /// bramki zgody nadawcy — sesja używa
    /// [`ThoughtQueue::flush_consented`].
    pub fn flush<F>(
        &mut self,
        audio_allowed: bool,
        now: f64,
        deliver: &mut F,
    ) -> Vec<ThoughtDelivery>
    where
        F: FnMut(&str) -> &'static str,
    {
        self.flush_consented(audio_allowed, now, true, deliver)
    }

    /// Wypowiada kolejkę po kolei z bramką zgody nadawcy:
    /// myśl z jednorazową zgodą jawnej komendy `mysl` idzie
    /// zawsze (dokończenie jawnej transmisji po akceptacji),
    /// myśl bez takiej zgody tylko, gdy lokalny właściciel
    /// świadomie włączył transmisje automatyczne
    /// (`automatic_enabled`, komenda `zgoda wlacz`). Bez
    /// zgody kolejka zatrzymuje się na pierwszej myśli bez
    /// zgody (kolejność FIFO, bez przeskakiwania) i nic
    /// więcej nie jest wysyłane; przed akceptacją
    /// (`audio_allowed == false`) nie idzie nic.
    pub fn flush_consented<F>(
        &mut self,
        audio_allowed: bool,
        now: f64,
        automatic_enabled: bool,
        deliver: &mut F,
    ) -> Vec<ThoughtDelivery>
    where
        F: FnMut(&str) -> &'static str,
    {
        let mut deliveries = self.expire(now);
        if !audio_allowed {
            return deliveries;
        }
        loop {
            let consented = match self.queue.front() {
                Some(thought) => {
                    thought.explicit_consent || automatic_enabled
                }
                None => break,
            };
            if !consented {
                break;
            }
            let thought = self.queue.pop_front().unwrap();
            let mode = deliver(&thought.text);
            deliveries.push(ThoughtDelivery {
                status: "sent",
                text: thought.text,
                peer_id: thought.peer_id,
                mode: Some(mode),
                reason: None,
            });
        }
        deliveries
    }

    pub fn clear(&mut self, reason: &str) -> Vec<ThoughtDelivery> {
        let cleared = self
            .queue
            .drain(..)
            .map(|thought| ThoughtDelivery {
                status: "cleared",
                text: thought.text,
                peer_id: thought.peer_id,
                mode: None,
                reason: Some(reason.to_string()),
            })
            .collect();
        cleared
    }

    fn expire(&mut self, now: f64) -> Vec<ThoughtDelivery> {
        let mut expired = Vec::new();
        while let Some(front) = self.queue.front() {
            if front.deadline > now {
                break;
            }
            let thought = self.queue.pop_front().unwrap();
            expired.push(ThoughtDelivery {
                status: "expired",
                text: thought.text,
                peer_id: thought.peer_id,
                mode: None,
                reason: Some(
                    "timeout oczekiwania na akceptację".to_string(),
                ),
            });
        }
        expired
    }
}
