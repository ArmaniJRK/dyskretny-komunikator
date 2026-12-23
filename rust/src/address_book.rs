//! Książka adresowa: połączenie tylko ze znajomym (friend+enabled).
//! Odpowiednik reguł z communicator.py.

use std::collections::BTreeMap;
use std::fmt;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Relation {
    Friend,
    Acquaintance,
    Blocked,
    SelfUser,
}

impl Relation {
    pub fn label_pl(&self) -> &'static str {
        match self {
            Relation::Friend => "znajomy",
            Relation::Acquaintance => "kontakt (bez połączenia)",
            Relation::Blocked => "zablokowany",
            Relation::SelfUser => "ja",
        }
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct User {
    pub id: String,
    pub display_name: String,
    pub relation: Relation,
    pub enabled: bool,
    pub network_id: Option<String>,
    pub dog_flag: bool,
    pub alert_distance_m: f64,
}

impl User {
    pub fn new(id: &str, display_name: &str, relation: Relation) -> Self {
        User {
            id: id.to_lowercase(),
            display_name: display_name.to_string(),
            relation,
            enabled: true,
            network_id: None,
            dog_flag: false,
            alert_distance_m: 250.0,
        }
    }

    /// Reguła nadrzędna: łączyć się może tylko friend+enabled.
    pub fn can_connect(&self) -> bool {
        self.relation == Relation::Friend && self.enabled
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum BookError {
    NotFriend(String),
    UnknownUser(String),
    ReservedId(String),
    Duplicate(String),
}

impl fmt::Display for BookError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            BookError::NotFriend(id) => write!(
                f,
                "Brak połączenia: użytkownik '{id}' nie jest aktywnym \
                 znajomym (friend+enabled) z książki adresowej."
            ),
            BookError::UnknownUser(id) => {
                write!(f, "Brak użytkownika '{id}' w książce adresowej.")
            }
            BookError::ReservedId(id) => {
                write!(f, "Id '{id}' jest zarezerwowane (all/noone).")
            }
            BookError::Duplicate(id) => {
                write!(f, "Użytkownik '{id}' już jest w książce.")
            }
        }
    }
}

impl std::error::Error for BookError {}

#[derive(Debug, Clone)]
pub struct AddressBook {
    pub self_user: User,
    pub users: BTreeMap<String, User>,
}

impl AddressBook {
    pub fn new(self_user: User) -> Self {
        AddressBook {
            self_user,
            users: BTreeMap::new(),
        }
    }

    pub fn add_user(&mut self, user: User) -> Result<&User, BookError> {
        if user.id == "all" || user.id == "noone" {
            return Err(BookError::ReservedId(user.id.clone()));
        }
        if self.users.contains_key(&user.id) {
            return Err(BookError::Duplicate(user.id.clone()));
        }
        let id = user.id.clone();
        self.users.insert(id.clone(), user);
        Ok(&self.users[&id])
    }

    pub fn remove_user(&mut self, id: &str) -> Result<User, BookError> {
        self.users
            .remove(&id.to_lowercase())
            .ok_or_else(|| BookError::UnknownUser(id.to_string()))
    }

    pub fn get(&self, id: &str) -> Option<&User> {
        self.users.get(&id.to_lowercase())
    }

    pub fn can_connect(&self, id: &str) -> bool {
        self.get(id).map(|u| u.can_connect()).unwrap_or(false)
    }

    /// Zwraca znajomego albo odmawia — obcy nie może się połączyć.
    pub fn require_friend(&self, id: &str) -> Result<&User, BookError> {
        match self.get(id) {
            Some(user) if user.can_connect() => Ok(user),
            _ => Err(BookError::NotFriend(id.to_lowercase())),
        }
    }

    pub fn friends(&self) -> Vec<&User> {
        self.users.values().filter(|u| u.can_connect()).collect()
    }

    pub fn set_dog_flag(
        &mut self,
        id: &str,
        flagged: bool,
        alert_distance_m: Option<f64>,
    ) -> Result<&User, BookError> {
        let key = id.to_lowercase();
        let user = self
            .users
            .get_mut(&key)
            .ok_or_else(|| BookError::UnknownUser(id.to_string()))?;
        user.dog_flag = flagged;
        if let Some(distance) = alert_distance_m {
            user.alert_distance_m = distance;
        }
        Ok(user)
    }
}
