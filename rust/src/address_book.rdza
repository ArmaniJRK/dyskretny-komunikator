//! Książka adresowa: połączenie tylko ze znajomym (friend+enabled).
//! Odpowiednik reguł z communicator.py.
//!
//! Właściciel książki jest zawsze lokalny: każdy użytkownik
//! u siebie jest „Armanim” swojego systemu i zarządza tylko
//! własną książką. Nie ma globalnego administratora i nikt
//! z zewnątrz nie ma ROOT_PERMISSION w cudzym systemie;
//! przykłady z imieniem Armani to przykładowy lokalny
//! użytkownik.
//!
//! Reguła ID (Armani, 2026-12-23): podstawowe ID użytkownika to
//! adres sieciowy (`network_id`: MAC/IP/pager-capcode itd.), jak
//! pager bez numeru telefonu — wpis działa bez telefonu. Numer
//! telefonu (`phone`) to opcjonalne alternatywne ID: własny numer
//! użytkownika i numer wpisany przy kontakcie w książce innego
//! użytkownika; rozpoznawanie/łączenie po numerze działa tak samo
//! jak po adresie sieciowym. Telefon nigdy nie jest wymagany, nie
//! zastępuje adresu sieciowego, a sam numer nie daje połączenia
//! obcemu (nadal friend+enabled i akceptacja odbiorcy).

use std::collections::BTreeMap;
use std::fmt;

use crate::network_id::{
    is_primary_network_id, normalize_network_id, normalize_phone_number,
    phone_from_network_id, NetworkIdError,
};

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
    /// Podstawowe ID: adres sieciowy (MAC/IP/pager/...), nigdy
    /// telefon. Wpis działa bez telefonu.
    pub network_id: Option<String>,
    /// Opcjonalne alternatywne ID: numer telefonu w E.164
    /// (`+48600100200`). Nigdy nie jest wymagany i nie zastępuje
    /// adresu sieciowego.
    pub phone: Option<String>,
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
            phone: None,
            dog_flag: false,
            alert_distance_m: 250.0,
        }
    }

    /// Ustawia podstawowe ID (adres sieciowy) w postaci
    /// kanonicznej. Telefon (`phone:`/`msisdn:`/`+48...`) jest
    /// odrzucany — to tylko ID alternatywne, patrz `set_phone`.
    pub fn set_network_id(
        &mut self,
        value: Option<&str>,
    ) -> Result<(), BookError> {
        self.network_id = match value {
            None => None,
            Some(raw) if raw.trim().is_empty() => None,
            Some(raw) => {
                let normalized = normalize_network_id(raw)?;
                if !is_primary_network_id(&normalized) {
                    return Err(NetworkIdError::PhoneNotPrimary(
                        raw.trim().to_string(),
                    )
                    .into());
                }
                Some(normalized)
            }
        };
        Ok(())
    }

    /// Ustawia opcjonalny numer telefonu (ID alternatywne),
    /// normalizowany do E.164; `None` (albo pusty) czyści numer.
    /// Zły numer jest odrzucany, poprzednia wartość zostaje.
    pub fn set_phone(
        &mut self,
        value: Option<&str>,
    ) -> Result<(), BookError> {
        self.phone = match value {
            None => None,
            Some(raw) if raw.trim().is_empty() => None,
            Some(raw) => Some(normalize_phone_number(raw)?),
        };
        Ok(())
    }

    pub fn with_network_id(
        mut self,
        value: &str,
    ) -> Result<Self, BookError> {
        self.set_network_id(Some(value))?;
        Ok(self)
    }

    pub fn with_phone(mut self, value: &str) -> Result<Self, BookError> {
        self.set_phone(Some(value))?;
        Ok(self)
    }

    /// Walidacja i normalizacja pól ustawionych wprost (np. przy
    /// wczytaniu starej książki): `network_id` jest normalizowane
    /// i musi być podstawowe, `phone` normalizowane do E.164,
    /// zły numer odrzucany.
    ///
    /// Migracja jak w Pythonie: `phone:`/`msisdn:` wpisane jako
    /// `network_id` nie staje się podstawowym ID, tylko przechodzi
    /// do pola `phone` (jeśli numeru jeszcze nie ma; sprzeczny
    /// numer już wpisany w `phone` to błąd), a `network_id`
    /// zostaje puste — wpis działa dalej bez telefonu.
    pub fn validate_and_normalize(&mut self) -> Result<(), BookError> {
        if let Some(raw) = self.phone.take() {
            if !raw.trim().is_empty() {
                self.phone = Some(normalize_phone_number(&raw)?);
            }
        }
        if let Some(raw) = self.network_id.take() {
            if raw.trim().is_empty() {
                return Ok(());
            }
            let normalized = normalize_network_id(&raw)?;
            if is_primary_network_id(&normalized) {
                self.network_id = Some(normalized);
            } else {
                let number = phone_from_network_id(&normalized)
                    .unwrap_or_default();
                match &self.phone {
                    None => self.phone = Some(number),
                    Some(existing) if *existing == number => {}
                    Some(existing) => {
                        return Err(BookError::DuplicatePhone(format!(
                            "{} (wpisany {existing}, z network_id {number})",
                            self.id
                        )));
                    }
                }
            }
        }
        Ok(())
    }

    /// Reguła nadrzędna: łączyć się może tylko friend+enabled.
    /// Sam numer telefonu ani sam adres sieciowy tego nie zmienia.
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
    DuplicateNetworkId(String),
    DuplicatePhone(String),
    NetworkId(NetworkIdError),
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
                write!(
                    f,
                    "Id '{id}' jest zarezerwowane (all/noone/chatbot)."
                )
            }
            BookError::Duplicate(id) => {
                write!(f, "Użytkownik '{id}' już jest w książce.")
            }
            BookError::DuplicateNetworkId(id) => write!(
                f,
                "Adres sieciowy '{id}' jest już przypisany do innego \
                 użytkownika w książce. Adres musi być unikalny."
            ),
            BookError::DuplicatePhone(phone) => write!(
                f,
                "Numer telefonu '{phone}' jest już przypisany do innego \
                 użytkownika w książce. Numer musi być unikalny."
            ),
            BookError::NetworkId(error) => write!(f, "{error}"),
        }
    }
}

impl std::error::Error for BookError {}

impl From<NetworkIdError> for BookError {
    fn from(error: NetworkIdError) -> Self {
        BookError::NetworkId(error)
    }
}

#[derive(Debug, Clone)]
pub struct AddressBook {
    pub self_user: User,
    pub users: BTreeMap<String, User>,
}

impl AddressBook {
    /// Książka z właścicielem; jego ID jest normalizowane
    /// (migracja `phone:` z `network_id` do `phone` jak w
    /// `User::validate_and_normalize`). Nieprawidłowe ID/numer
    /// właściciela to błąd programisty — użyj `try_new`, żeby
    /// dostać `Result` zamiast paniki.
    pub fn new(self_user: User) -> Self {
        Self::try_new(self_user)
            .expect("nieprawidłowe ID/numer właściciela książki")
    }

    pub fn try_new(mut self_user: User) -> Result<Self, BookError> {
        self_user.validate_and_normalize()?;
        Ok(AddressBook {
            self_user,
            users: BTreeMap::new(),
        })
    }

    /// Wszyscy w książce: właściciel + kontakty.
    fn everyone(&self) -> impl Iterator<Item = &User> {
        std::iter::once(&self.self_user).chain(self.users.values())
    }

    /// Unikalność adresu sieciowego i telefonu w książce
    /// (właściciel też się liczy); `except_id` pomija samego
    /// użytkownika, któremu właśnie ustawiamy wartość.
    fn check_unique(
        &self,
        except_id: &str,
        network_id: Option<&str>,
        phone: Option<&str>,
    ) -> Result<(), BookError> {
        for user in self.everyone() {
            if user.id == except_id {
                continue;
            }
            if let (Some(wanted), Some(existing)) =
                (network_id, user.network_id.as_deref())
            {
                if wanted == existing {
                    return Err(BookError::DuplicateNetworkId(
                        wanted.to_string(),
                    ));
                }
            }
            if let (Some(wanted), Some(existing)) =
                (phone, user.phone.as_deref())
            {
                if wanted == existing {
                    return Err(BookError::DuplicatePhone(
                        wanted.to_string(),
                    ));
                }
            }
        }
        Ok(())
    }

    pub fn add_user(&mut self, mut user: User) -> Result<&User, BookError> {
        // "chatbot" to bot (patrz chatbot.rs), nie człowiek
        // ani znajomy — nie wolno dodać go do książki.
        if user.id == "all"
            || user.id == "noone"
            || user.id == crate::chatbot::CHATBOT_ID
        {
            return Err(BookError::ReservedId(user.id.clone()));
        }
        if user.id == self.self_user.id
            || self.users.contains_key(&user.id)
        {
            return Err(BookError::Duplicate(user.id.clone()));
        }
        // Normalizacja + migracja phone: z network_id; zły numer
        // albo zły adres odrzuca cały wpis.
        user.validate_and_normalize()?;
        self.check_unique(
            &user.id,
            user.network_id.as_deref(),
            user.phone.as_deref(),
        )?;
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

    /// Znajduje użytkownika (właściciela albo kontakt) po
    /// podstawowym adresie sieciowym, w dowolnej poprawnej
    /// postaci (MAC z myślnikami, `pager:`/`capcode:` itd.).
    /// Telefon tu nie pasuje — od tego jest `find_by_phone`.
    pub fn find_by_network_id(&self, value: &str) -> Option<&User> {
        let normalized = normalize_network_id(value).ok()?;
        if !is_primary_network_id(&normalized) {
            return None;
        }
        self.everyone().find(|user| {
            user.network_id.as_deref() == Some(normalized.as_str())
        })
    }

    /// Znajduje użytkownika (właściciela albo kontakt) po
    /// opcjonalnym numerze telefonu, w dowolnej poprawnej
    /// postaci (E.164, polski 9-cyfrowy, `phone:`/`msisdn:`).
    pub fn find_by_phone(&self, value: &str) -> Option<&User> {
        let normalized = normalize_phone_number(value).ok()?;
        self.everyone().find(|user| {
            user.phone.as_deref() == Some(normalized.as_str())
        })
    }

    /// Czy selektor (id, adres sieciowy albo numer telefonu)
    /// wskazuje aktywnego znajomego. Sam numer obcego nie łączy.
    pub fn can_connect(&self, selector: &str) -> bool {
        self.require_friend(selector).is_ok()
    }

    /// Zwraca znajomego albo odmawia — obcy nie może się połączyć.
    /// Selektor to id, podstawowy adres sieciowy albo opcjonalny
    /// numer telefonu; rozpoznawanie po numerze działa tak samo
    /// jak po adresie, ale nadal tylko dla friend+enabled.
    pub fn require_friend(
        &self,
        selector: &str,
    ) -> Result<&User, BookError> {
        let selector = selector.trim();
        let lowered = selector.to_lowercase();
        if lowered == "all"
            || lowered == "noone"
            || lowered == crate::chatbot::CHATBOT_ID
        {
            // Chatbot to bot, nie znajomy: nie da się do niego
            // zadzwonić ani wysłać wiadomości jak do człowieka.
            return Err(BookError::NotFriend(lowered));
        }
        let found = self
            .get(selector)
            .or_else(|| self.find_by_network_id(selector))
            .or_else(|| self.find_by_phone(selector));
        match found {
            Some(user) if user.can_connect() => Ok(user),
            _ => Err(BookError::NotFriend(selector.to_string())),
        }
    }

    /// Rozwija selektor na listę znajomych:
    /// `all` -> wszyscy aktywni znajomi, `noone` -> pusta lista,
    /// id / adres sieciowy / numer telefonu -> jeden znajomy
    /// (reguła książki: obcy, wyłączony i właściciel to błąd,
    /// tak samo po numerze jak po adresie).
    pub fn resolve_selection(
        &self,
        selector: &str,
    ) -> Result<Vec<&User>, BookError> {
        let selector = selector.trim();
        match selector.to_lowercase().as_str() {
            "all" => return Ok(self.friends()),
            "noone" => return Ok(Vec::new()),
            _ => {}
        }
        // Gołe id nieznanego użytkownika to odmowa połączenia,
        // a nie błąd składni adresu/numeru.
        let plain_id = selector
            .chars()
            .all(|c| c.is_alphanumeric() || c == '-' || c == '_');
        if self.get(selector).is_none()
            && !plain_id
            && normalize_network_id(selector).is_err()
            && normalize_phone_number(selector).is_err()
        {
            return Err(BookError::NetworkId(
                NetworkIdError::InvalidNetworkId(selector.to_string()),
            ));
        }
        Ok(vec![self.require_friend(selector)?])
    }

    pub fn friends(&self) -> Vec<&User> {
        self.users.values().filter(|u| u.can_connect()).collect()
    }

    /// Ustawia podstawowy adres sieciowy właściciela albo
    /// kontaktu. Telefon (`phone:`/`msisdn:`/`+48...`) jest
    /// odrzucany: nie zastępuje adresu sieciowego, ustaw go
    /// przez `set_phone`. Adres musi być unikalny w książce.
    pub fn set_network_id(
        &mut self,
        id: &str,
        network_id: &str,
    ) -> Result<&User, BookError> {
        let normalized = normalize_network_id(network_id)?;
        if !is_primary_network_id(&normalized) {
            return Err(NetworkIdError::PhoneNotPrimary(
                network_id.trim().to_string(),
            )
            .into());
        }
        let key = id.to_lowercase();
        if key != self.self_user.id && !self.users.contains_key(&key) {
            return Err(BookError::UnknownUser(id.to_string()));
        }
        self.check_unique(&key, Some(&normalized), None)?;
        if key == self.self_user.id {
            self.self_user.network_id = Some(normalized);
            Ok(&self.self_user)
        } else {
            let user = self.users.get_mut(&key).expect("sprawdzony wyżej");
            user.network_id = Some(normalized);
            Ok(user)
        }
    }

    /// Ustawia opcjonalny numer telefonu (ID alternatywne)
    /// właściciela albo kontaktu; `None` czyści numer. Numer
    /// jest normalizowany do E.164, zły odrzucany, a numer już
    /// przypisany do kogoś innego w książce to duplikat.
    pub fn set_phone(
        &mut self,
        id: &str,
        phone: Option<&str>,
    ) -> Result<&User, BookError> {
        let normalized = match phone {
            None => None,
            Some(raw) if raw.trim().is_empty() => None,
            Some(raw) => Some(normalize_phone_number(raw)?),
        };
        let key = id.to_lowercase();
        if key != self.self_user.id && !self.users.contains_key(&key) {
            return Err(BookError::UnknownUser(id.to_string()));
        }
        self.check_unique(&key, None, normalized.as_deref())?;
        if key == self.self_user.id {
            self.self_user.phone = normalized;
            Ok(&self.self_user)
        } else {
            let user = self.users.get_mut(&key).expect("sprawdzony wyżej");
            user.phone = normalized;
            Ok(user)
        }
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
