//! Maszyna stanów połączenia 1:1. Domyślnie disabled, audio
//! dopiero po akceptacji odbiorcy. Odpowiednik CallManager
//! z communicator.py (bez timeoutu dzwonienia opartego o zegar
//! ścienny — tick() przyjmuje czas monotoniczny w sekundach).

use std::fmt;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CallState {
    Idle,      // disabled: brak połączenia
    Calling,   // inicjuję, czekam na decyzję
    Ringing,   // przychodzące, dzwoneczek
    Connected, // zaakceptowane, audio dozwolone
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CallError {
    WrongState(CallState),
    NoIncoming,
}

impl fmt::Display for CallError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            CallError::WrongState(state) => write!(
                f,
                "Nie można inicjować połączenia w stanie {state:?}. \
                 Najpierw zakończ bieżące (rozlacz)."
            ),
            CallError::NoIncoming => {
                write!(f, "Brak połączenia przychodzącego do zaakceptowania.")
            }
        }
    }
}

impl std::error::Error for CallError {}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum InviteAction {
    Ring,
    Duplicate,
    AcceptAgain,
    Busy,
}

#[derive(Debug, Clone)]
pub struct CallManager {
    pub peer_id: String,
    pub state: CallState,
    pub call_id: Option<String>,
    pub dnd: bool,
    ring_timeout_seconds: f64,
    deadline: Option<f64>,
    counter: u64,
}

impl CallManager {
    pub fn new(peer_id: &str) -> Self {
        CallManager {
            peer_id: peer_id.to_string(),
            state: CallState::Idle,
            call_id: None,
            dnd: false,
            ring_timeout_seconds: 30.0,
            deadline: None,
            counter: 0,
        }
    }

    /// Audio płynie wyłącznie po akceptacji połączenia.
    pub fn audio_allowed(&self) -> bool {
        self.state == CallState::Connected
    }

    pub fn should_ring(&self) -> bool {
        self.state == CallState::Ringing
    }

    pub fn toggle_dnd(&mut self) -> bool {
        self.dnd = !self.dnd;
        self.dnd
    }

    pub fn initiate(&mut self, now: f64) -> Result<String, CallError> {
        if self.state != CallState::Idle {
            return Err(CallError::WrongState(self.state));
        }
        self.counter += 1;
        let call_id = format!("call-{}-{}", self.peer_id, self.counter);
        self.call_id = Some(call_id.clone());
        self.state = CallState::Calling;
        self.deadline = Some(now + self.ring_timeout_seconds);
        Ok(call_id)
    }

    pub fn on_invite(&mut self, call_id: &str, now: f64) -> InviteAction {
        match self.state {
            CallState::Idle => {
                self.call_id = Some(call_id.to_string());
                self.state = CallState::Ringing;
                self.deadline = Some(now + self.ring_timeout_seconds);
                InviteAction::Ring
            }
            _ if self.call_id.as_deref() == Some(call_id) => {
                if self.state == CallState::Ringing {
                    InviteAction::Duplicate
                } else {
                    InviteAction::AcceptAgain
                }
            }
            _ => InviteAction::Busy,
        }
    }

    pub fn accept(&mut self) -> Result<String, CallError> {
        if self.state != CallState::Ringing {
            return Err(CallError::NoIncoming);
        }
        self.state = CallState::Connected;
        self.deadline = None;
        Ok(self.call_id.clone().unwrap_or_default())
    }

    pub fn reject(&mut self) -> Result<String, CallError> {
        if self.state != CallState::Ringing {
            return Err(CallError::NoIncoming);
        }
        let call_id = self.call_id.clone().unwrap_or_default();
        self.reset();
        Ok(call_id)
    }

    pub fn end(&mut self) -> Option<String> {
        if self.state == CallState::Idle {
            return None;
        }
        let call_id = self.call_id.clone();
        self.reset();
        call_id
    }

    pub fn on_accept(&mut self, call_id: &str) -> bool {
        if self.state == CallState::Calling
            && self.call_id.as_deref() == Some(call_id)
        {
            self.state = CallState::Connected;
            self.deadline = None;
            true
        } else {
            false
        }
    }

    pub fn on_remote_end(&mut self, call_id: &str) -> bool {
        if self.state != CallState::Idle
            && self.call_id.as_deref() == Some(call_id)
        {
            self.reset();
            true
        } else {
            false
        }
    }

    /// Timeout dzwonienia; zwraca true, gdy połączenie wygasło.
    pub fn tick(&mut self, now: f64) -> bool {
        if matches!(self.state, CallState::Calling | CallState::Ringing)
            && self.deadline.map(|d| now >= d).unwrap_or(false)
        {
            self.reset();
            true
        } else {
            false
        }
    }

    fn reset(&mut self) {
        self.state = CallState::Idle;
        self.call_id = None;
        self.deadline = None;
    }
}
