//! Klient XCAP (XML Configuration Access Protocol, RFC 4825)
//! — odpowiednik xcap.py i node/src/xcap.js w zakresie
//! rdzenia, tylko biblioteka standardowa, zero crates.
//!
//! XCAP przechowuje na serwerze użytkownika dokumenty XML,
//! m.in. resource-lists (RFC 4826, listy kontaktów)
//! i pres-rules (RFC 5025, reguły autoryzacji prezencji,
//! czyli kto może widzieć dostępność użytkownika).
//!
//! ZASADY PRYWATNOŚCI (jak w Pythonie i Node):
//! - Domyślnie WYŁĄCZONE. Bez świadomej konfiguracji przez
//!   użytkownika (adres serwera XCAP + użytkownik XCAP,
//!   parametry konstruktora albo zmienne środowiskowe
//!   `COMMUNICATOR_XCAP_URL` i `COMMUNICATOR_XCAP_USER`)
//!   klient jest nieaktywny, każda operacja zgłasza
//!   [`XcapError::Disabled`] i transport nie jest wołany.
//! - Nie ma synchronizacji w tle: lista kontaktów i reguły
//!   wychodzą tylko przy jawnym wywołaniu `put_*` przez
//!   użytkownika i tylko na serwer przez niego wskazany.
//! - pres-rules mapują się na friend+enabled z książki
//!   adresowej: allow tylko dla aktywnego znajomego, każdy
//!   inny (kontakt, wyłączony, zablokowany, obcy spoza
//!   książki) dostaje odmowę. Reguła allow z serwera dla
//!   obcego nie omija książki — sprawdza to
//!   [`pres_rules_allow`] /
//!   [`XcapClient::check_pres_rule_with_book`].
//! - Moduł nie używa telemetrii i nie loguje identyfikatorów.
//!
//! Transport jest wstrzykiwany przez trait
//! [`XcapTransport`]. Jedyna implementacja w rdzeniu to
//! [`InMemoryXcapTransport`] (dokumenty w pamięci, do testów
//! i pracy offline, z obsługą ETag/If-Match i konfliktem
//! 412). Transportu HTTP tu NIE ma: bez crates std nie daje
//! klienta HTTP/TLS, więc prawdziwy serwer IMS/XCAP wymaga
//! własnej implementacji traitu przez wywołującego (np. na
//! bazie std::net dla http albo zewnętrznego stosu TLS poza
//! rdzeniem). Prawdziwy serwer nie był testowany; testy
//! działają na transporcie pamięciowym.
//!
//! XML: własny minimalny builder/parser tylko dla formatów
//! resource-lists i pres-rules (ręczne parsowanie stringów,
//! escapowanie encji), bez zewnętrznego parsera i bez regexa
//! (std go nie ma). To nie jest ogólny parser XML: obsługuje
//! elementy list/entry/display-name oraz rule/one/
//! sub-handling, atrybuty w dowolnej kolejności, cudzysłowy
//! pojedyncze i podwójne, prefiksy przestrzeni nazw, encje
//! XML (też numeryczne), komentarze, deklarację XML i CDATA
//! w tekście. Dokumenty o innej strukturze mogą nie zostać
//! rozpoznane. Limit dokumentu jak w Pythonie: 1 MB.
//!
//! ETag: klient pamięta ETag z odpowiedzi GET/PUT i wysyła
//! go jako If-Match przy kolejnym PUT tego samego dokumentu.
//! Konflikt (412 Precondition Failed) zgłasza
//! [`XcapError::Conflict`] i niczego nie nadpisuje po cichu.

use std::collections::BTreeMap;
use std::fmt;

use crate::address_book::{AddressBook, User};
use crate::network_id::normalize_network_id;

/// Zmienna środowiskowa adresu serwera XCAP (jak w xcap.py).
pub const ENV_XCAP_URL: &str = "COMMUNICATOR_XCAP_URL";
/// Zmienna środowiskowa użytkownika XCAP (jak w xcap.py).
pub const ENV_XCAP_USER: &str = "COMMUNICATOR_XCAP_USER";

/// AUID dokumentu resource-lists (RFC 4826).
pub const RESOURCE_LISTS_APP: &str = "resource-lists";
/// AUID dokumentu pres-rules (RFC 5025).
pub const PRES_RULES_APP: &str = "pres-rules";
/// Content-Type dokumentu resource-lists.
pub const RESOURCE_LISTS_CONTENT_TYPE: &str =
    "application/resource-lists+xml";
/// Content-Type dokumentu pres-rules.
pub const PRES_RULES_CONTENT_TYPE: &str = "application/auth-policy+xml";

const NS_RESOURCE_LISTS: &str = "urn:ietf:params:xml:ns:resource-lists";
const NS_COMMON_POLICY: &str = "urn:ietf:params:xml:ns:common-policy";
const NS_PRES_RULES: &str = "urn:ietf:params:xml:ns:pres-rules";
const MAX_XML_BYTES: usize = 1_000_000;

/// Błąd klienta XCAP (konfiguracja, transport, HTTP albo XML).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum XcapError {
    /// XCAP nie jest skonfigurowany: klient wyłączony,
    /// nic nie wysyła.
    Disabled,
    /// 412: dokument zmienił się na serwerze (ETag/If-Match).
    Conflict(String),
    /// Serwer zwrócił nieoczekiwany status HTTP.
    Http { status: u16, message: String },
    /// Nieprawidłowy XML albo dokument o złej strukturze.
    Xml(String),
    /// Błąd transportu wstrzykniętego przez wywołującego.
    Transport(String),
    /// Nieprawidłowa konfiguracja (URL serwera/użytkownik).
    InvalidConfig(String),
}

impl fmt::Display for XcapError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            XcapError::Disabled => write!(
                f,
                "XCAP wyłączony: podaj świadomie adres serwera \
                 ({ENV_XCAP_URL}) i użytkownika XCAP \
                 ({ENV_XCAP_USER}). Nic nie zostało wysłane."
            ),
            XcapError::Conflict(application) => write!(
                f,
                "Dokument {application} zmienił się na serwerze \
                 XCAP (konflikt ETag/412). Odczytaj go ponownie \
                 i zdecyduj świadomie; nic nie nadpisano."
            ),
            XcapError::Http { message, .. } => write!(f, "{message}"),
            XcapError::Xml(message)
            | XcapError::Transport(message)
            | XcapError::InvalidConfig(message) => {
                write!(f, "{message}")
            }
        }
    }
}

impl std::error::Error for XcapError {}

// ---------------------------------------------------------------------------
// Transport (wstrzykiwany)
// ---------------------------------------------------------------------------

/// Odpowiedź transportu XCAP: status HTTP, treść i nagłówki.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct XcapResponse {
    pub status: u16,
    pub body: Vec<u8>,
    pub headers: Vec<(String, String)>,
}

impl XcapResponse {
    pub fn new(status: u16) -> Self {
        XcapResponse {
            status,
            body: Vec::new(),
            headers: Vec::new(),
        }
    }

    /// Nagłówek po nazwie, bez względu na wielkość liter.
    pub fn header(&self, name: &str) -> Option<&str> {
        self.headers
            .iter()
            .find(|(key, _)| key.eq_ignore_ascii_case(name))
            .map(|(_, value)| value.as_str())
    }

    /// Treść jako tekst UTF-8; nieprawidłowe UTF-8 to błąd XML.
    pub fn body_text(&self) -> Result<String, XcapError> {
        String::from_utf8(self.body.clone()).map_err(|_| {
            XcapError::Xml(
                "Dokument XCAP nie jest poprawnym UTF-8.".to_string(),
            )
        })
    }
}

/// Transport XCAP wstrzykiwany przez wywołującego.
///
/// Rdzeń dostarcza tylko [`InMemoryXcapTransport`]; transport
/// HTTP wymaga własnej implementacji poza rdzeniem (std bez
/// crates nie ma klienta HTTP/TLS — patrz nagłówek modułu).
/// Metody to `GET`/`PUT`/`DELETE`, nagłówki jako pary
/// nazwa/wartość (m.in. `Content-Type`, `Accept`, `If-Match`).
pub trait XcapTransport {
    fn request(
        &mut self,
        method: &str,
        url: &str,
        body: Option<&[u8]>,
        headers: &[(String, String)],
    ) -> Result<XcapResponse, XcapError>;
}

/// Jedno wywołanie transportu pamięciowego (do testów:
/// widać m.in., czy poszedł nagłówek If-Match).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct XcapCall {
    pub method: String,
    pub url: String,
    pub headers: Vec<(String, String)>,
    pub body: Option<Vec<u8>>,
}

impl XcapCall {
    /// Nagłówek wywołania po nazwie, bez względu na wielkość
    /// liter.
    pub fn header(&self, name: &str) -> Option<&str> {
        self.headers
            .iter()
            .find(|(key, _)| key.eq_ignore_ascii_case(name))
            .map(|(_, value)| value.as_str())
    }
}

/// Transport pamięciowy: mapa URL -> (XML, ETag). Do testów
/// i pracy offline; zapisuje listę wywołań w `calls`.
/// PUT z If-Match niezgodnym z bieżącym ETag (albo dla
/// nieistniejącego dokumentu) zwraca 412 i nic nie zapisuje,
/// jak serwer XCAP i transport z xcap.py.
#[derive(Debug, Clone, Default)]
pub struct InMemoryXcapTransport {
    pub documents: BTreeMap<String, (Vec<u8>, String)>,
    pub calls: Vec<XcapCall>,
    counter: u64,
}

impl InMemoryXcapTransport {
    pub fn new() -> Self {
        InMemoryXcapTransport::default()
    }

    /// Transport z wstępnie zapisanymi dokumentami
    /// (URL -> XML), każdy z własnym ETag.
    pub fn with_documents<'a>(
        documents: impl IntoIterator<Item = (&'a str, &'a str)>,
    ) -> Self {
        let mut transport = InMemoryXcapTransport::new();
        for (url, body) in documents {
            transport.store(url, body.as_bytes().to_vec());
        }
        transport
    }

    fn store(&mut self, url: &str, body: Vec<u8>) -> String {
        self.counter += 1;
        let etag = format!("\"{}\"", self.counter);
        self.documents
            .insert(url.to_string(), (body, etag.clone()));
        etag
    }
}

impl XcapTransport for InMemoryXcapTransport {
    fn request(
        &mut self,
        method: &str,
        url: &str,
        body: Option<&[u8]>,
        headers: &[(String, String)],
    ) -> Result<XcapResponse, XcapError> {
        self.calls.push(XcapCall {
            method: method.to_string(),
            url: url.to_string(),
            headers: headers.to_vec(),
            body: body.map(|bytes| bytes.to_vec()),
        });
        match method {
            "GET" => match self.documents.get(url) {
                None => Ok(XcapResponse::new(404)),
                Some((data, etag)) => Ok(XcapResponse {
                    status: 200,
                    body: data.clone(),
                    headers: vec![("ETag".to_string(), etag.clone())],
                }),
            },
            "PUT" => {
                let if_match = headers
                    .iter()
                    .find(|(key, _)| {
                        key.eq_ignore_ascii_case("If-Match")
                    })
                    .map(|(_, value)| value.as_str());
                let current = self.documents.get(url);
                if let Some(if_match) = if_match {
                    if current.map(|(_, etag)| etag.as_str())
                        != Some(if_match)
                    {
                        return Ok(XcapResponse::new(412));
                    }
                }
                let existed = current.is_some();
                let etag =
                    self.store(url, body.unwrap_or(&[]).to_vec());
                Ok(XcapResponse {
                    status: if existed { 200 } else { 201 },
                    body: Vec::new(),
                    headers: vec![("ETag".to_string(), etag)],
                })
            }
            "DELETE" => {
                if self.documents.remove(url).is_some() {
                    Ok(XcapResponse::new(200))
                } else {
                    Ok(XcapResponse::new(404))
                }
            }
            _ => Ok(XcapResponse::new(405)),
        }
    }
}

// ---------------------------------------------------------------------------
// Escapowanie XML
// ---------------------------------------------------------------------------

/// Escapowanie tekstu XML (`&`, `<`, `>`).
pub fn escape_xml_text(value: &str) -> String {
    value
        .replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
}

/// Escapowanie wartości atrybutu XML (jak tekst plus
/// cudzysłowy).
pub fn escape_xml_attr(value: &str) -> String {
    escape_xml_text(value)
        .replace('"', "&quot;")
        .replace('\'', "&apos;")
}

/// Odwraca escapowanie encji XML, też numerycznych
/// (`&#123;`, `&#x7B;`). Nieznana albo urwana encja to błąd,
/// jak w parserze ElementTree z xcap.py.
pub fn unescape_xml(value: &str) -> Result<String, XcapError> {
    let mut out = String::with_capacity(value.len());
    let mut rest = value;
    while let Some(index) = rest.find('&') {
        out.push_str(&rest[..index]);
        let after = &rest[index + 1..];
        let end = after.find(';').ok_or_else(|| {
            XcapError::Xml(format!(
                "Nieprawidłowy XML z serwera XCAP: urwana encja \
                 w {value:?}."
            ))
        })?;
        let entity = &after[..end];
        let decoded = match entity {
            "amp" => "&".to_string(),
            "lt" => "<".to_string(),
            "gt" => ">".to_string(),
            "quot" => "\"".to_string(),
            "apos" => "'".to_string(),
            _ => {
                let code = if let Some(hex) =
                    entity.strip_prefix("#x").or_else(|| {
                        entity.strip_prefix("#X")
                    })
                {
                    u32::from_str_radix(hex, 16).ok()
                } else if let Some(decimal) = entity.strip_prefix('#')
                {
                    decimal.parse::<u32>().ok()
                } else {
                    None
                };
                match code.and_then(char::from_u32) {
                    Some(ch) => ch.to_string(),
                    None => {
                        return Err(XcapError::Xml(format!(
                            "Nieprawidłowy XML z serwera XCAP: \
                             nieznana encja &{entity};."
                        )))
                    }
                }
            }
        };
        out.push_str(&decoded);
        rest = &after[end + 1..];
    }
    out.push_str(rest);
    Ok(out)
}

// ---------------------------------------------------------------------------
// Minimalny parser XML (tylko resource-lists i pres-rules)
// ---------------------------------------------------------------------------

#[derive(Debug, Clone, PartialEq, Eq)]
enum XmlToken {
    Start {
        local: String,
        attrs: Vec<(String, String)>,
    },
    End {
        local: String,
    },
    /// Tekst już po odwróceniu encji (CDATA dosłownie).
    Text(String),
}

fn local_name(name: &str) -> &str {
    name.rsplit(':').next().unwrap_or(name)
}

fn xml_name_ok(name: &str) -> bool {
    let mut parts = name.split(':');
    let valid_part = |part: &str| {
        !part.is_empty()
            && part.chars().next().is_some_and(|c| {
                c.is_ascii_alphabetic() || c == '_'
            })
            && part.chars().all(|c| {
                c.is_ascii_alphanumeric()
                    || matches!(c, '.' | '-' | '_')
            })
    };
    match (parts.next(), parts.next(), parts.next()) {
        (Some(only), None, None) => valid_part(only),
        (Some(prefix), Some(local), None) => {
            valid_part(prefix) && valid_part(local)
        }
        _ => false,
    }
}

fn parse_attrs(raw: &str) -> Result<Vec<(String, String)>, XcapError> {
    let mut attrs: Vec<(String, String)> = Vec::new();
    let mut rest = raw.trim();
    while !rest.is_empty() {
        let eq = rest.find('=').ok_or_else(|| {
            XcapError::Xml(format!(
                "Nieprawidłowy XML z serwera XCAP: atrybut bez \
                 wartości w {raw:?}."
            ))
        })?;
        let name = rest[..eq].trim();
        if !xml_name_ok(name) {
            return Err(XcapError::Xml(format!(
                "Nieprawidłowy XML z serwera XCAP: zła nazwa \
                 atrybutu {name:?}."
            )));
        }
        let after_eq = rest[eq + 1..].trim_start();
        let quote = after_eq.chars().next().ok_or_else(|| {
            XcapError::Xml(
                "Nieprawidłowy XML z serwera XCAP: urwany atrybut."
                    .to_string(),
            )
        })?;
        if quote != '"' && quote != '\'' {
            return Err(XcapError::Xml(format!(
                "Nieprawidłowy XML z serwera XCAP: wartość \
                 atrybutu {name:?} bez cudzysłowu."
            )));
        }
        let value_start = quote.len_utf8();
        let value_end = after_eq[value_start..]
            .find(quote)
            .ok_or_else(|| {
                XcapError::Xml(format!(
                    "Nieprawidłowy XML z serwera XCAP: urwana \
                     wartość atrybutu {name:?}."
                ))
            })?;
        let value =
            unescape_xml(&after_eq[value_start..value_start + value_end])?;
        if attrs.iter().any(|(key, _)| key == name) {
            return Err(XcapError::Xml(format!(
                "Nieprawidłowy XML z serwera XCAP: powtórzony \
                 atrybut {name:?}."
            )));
        }
        attrs.push((name.to_string(), value));
        rest = after_eq[value_start + value_end + quote.len_utf8()..]
            .trim_start();
    }
    Ok(attrs)
}

fn attr_value<'a>(
    attrs: &'a [(String, String)],
    name: &str,
) -> Option<&'a str> {
    attrs
        .iter()
        .find(|(key, _)| key == name)
        .map(|(_, value)| value.as_str())
}

/// Tokenizuje XML ręcznie: deklaracja/komentarze/DOCTYPE
/// pomijane, CDATA jako tekst dosłowny, elementy
/// samozamykające rozwijane do pary Start/End.
fn tokenize_xml(xml: &str) -> Result<Vec<XmlToken>, XcapError> {
    if xml.len() > MAX_XML_BYTES {
        return Err(XcapError::Xml(
            "Dokument XCAP za duży (limit 1 MB).".to_string(),
        ));
    }
    let invalid = |what: &str| {
        XcapError::Xml(format!(
            "Nieprawidłowy XML z serwera XCAP: {what}."
        ))
    };
    let mut tokens = Vec::new();
    let mut rest = xml;
    while !rest.is_empty() {
        let Some(index) = rest.find('<') else {
            tokens.push(XmlToken::Text(unescape_xml(rest)?));
            break;
        };
        if index > 0 {
            tokens.push(XmlToken::Text(unescape_xml(&rest[..index])?));
            rest = &rest[index..];
            continue;
        }
        // rest zaczyna się od '<'
        if let Some(after) = rest.strip_prefix("<!--") {
            let end = after
                .find("-->")
                .ok_or_else(|| invalid("urwany komentarz"))?;
            rest = &after[end + 3..];
        } else if let Some(after) = rest.strip_prefix("<![CDATA[") {
            let end = after
                .find("]]>")
                .ok_or_else(|| invalid("urwane CDATA"))?;
            tokens.push(XmlToken::Text(after[..end].to_string()));
            rest = &after[end + 3..];
        } else if let Some(after) = rest.strip_prefix("<?") {
            let end = after
                .find("?>")
                .ok_or_else(|| invalid("urwana deklaracja XML"))?;
            rest = &after[end + 2..];
        } else if let Some(after) = rest.strip_prefix("<!") {
            // DOCTYPE i podobne: minimalny parser pomija do '>'.
            let end = after
                .find('>')
                .ok_or_else(|| invalid("urwana deklaracja <!...>"))?;
            rest = &after[end + 1..];
        } else if let Some(after) = rest.strip_prefix("</") {
            let end = after
                .find('>')
                .ok_or_else(|| invalid("urwany znacznik zamykający"))?;
            let name = after[..end].trim();
            if !xml_name_ok(name) {
                return Err(invalid("zła nazwa znacznika zamykającego"));
            }
            tokens.push(XmlToken::End {
                local: local_name(name).to_string(),
            });
            rest = &after[end + 1..];
        } else {
            // Znacznik otwierający: '>' z pominięciem tych
            // w cudzysłowach wartości atrybutów.
            let mut quote: Option<char> = None;
            let mut end: Option<usize> = None;
            for (offset, ch) in rest.char_indices().skip(1) {
                match quote {
                    Some(open) if ch == open => quote = None,
                    Some(_) => {}
                    None if ch == '"' || ch == '\'' => {
                        quote = Some(ch)
                    }
                    None if ch == '>' => {
                        end = Some(offset);
                        break;
                    }
                    None if ch == '<' => {
                        return Err(invalid("zagnieżdżone '<'"));
                    }
                    None => {}
                }
            }
            let end =
                end.ok_or_else(|| invalid("urwany znacznik"))?;
            let inner = rest[1..end].trim();
            let (inner, self_closing) =
                match inner.strip_suffix('/') {
                    Some(stripped) => (stripped.trim_end(), true),
                    None => (inner, false),
                };
            let (name, attrs_raw) =
                match inner.find(char::is_whitespace) {
                    Some(split) => {
                        (&inner[..split], inner[split..].trim())
                    }
                    None => (inner, ""),
                };
            if !xml_name_ok(name) {
                return Err(invalid("zła nazwa znacznika"));
            }
            let local = local_name(name).to_string();
            tokens.push(XmlToken::Start {
                local: local.clone(),
                attrs: parse_attrs(attrs_raw)?,
            });
            if self_closing {
                tokens.push(XmlToken::End { local });
            }
            rest = &rest[end + 1..];
        }
    }
    Ok(tokens)
}

/// Sprawdza strukturę dokumentu: jeden element główny
/// o oczekiwanej nazwie lokalnej, poprawne zagnieżdżenie,
/// poza korzeniem tylko biały tekst.
fn parse_document(
    xml: &str,
    expected_root: &str,
    document_name: &str,
) -> Result<Vec<XmlToken>, XcapError> {
    let tokens = tokenize_xml(xml)?;
    let mut stack: Vec<String> = Vec::new();
    let mut root_seen = false;
    let mut root_closed = false;
    for token in &tokens {
        match token {
            XmlToken::Start { local, .. } => {
                if root_closed {
                    return Err(XcapError::Xml(format!(
                        "Dokument XCAP nie jest {document_name}: \
                         treść po elemencie głównym."
                    )));
                }
                if !root_seen {
                    if local != expected_root {
                        return Err(XcapError::Xml(format!(
                            "Dokument XCAP nie jest \
                             {document_name}."
                        )));
                    }
                    root_seen = true;
                }
                stack.push(local.clone());
            }
            XmlToken::End { local } => match stack.pop() {
                Some(open) if open == *local => {
                    if stack.is_empty() {
                        root_closed = true;
                    }
                }
                _ => {
                    return Err(XcapError::Xml(format!(
                        "Nieprawidłowy XML z serwera XCAP: \
                         niedopasowany znacznik </{local}>."
                    )))
                }
            },
            XmlToken::Text(text) => {
                if stack.is_empty() && !text.trim().is_empty() {
                    return Err(XcapError::Xml(format!(
                        "Dokument XCAP nie jest {document_name}."
                    )));
                }
            }
        }
    }
    if !root_seen || !stack.is_empty() {
        return Err(XcapError::Xml(format!(
            "Dokument XCAP nie jest {document_name}."
        )));
    }
    Ok(tokens)
}

// ---------------------------------------------------------------------------
// resource-lists (RFC 4826)
// ---------------------------------------------------------------------------

/// Wpis listy kontaktów: URI i opcjonalna nazwa wyświetlana.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ResourceListEntry {
    pub uri: String,
    pub display_name: String,
}

impl ResourceListEntry {
    pub fn new(uri: &str, display_name: &str) -> Self {
        ResourceListEntry {
            uri: uri.to_string(),
            display_name: display_name.to_string(),
        }
    }
}

/// Lista kontaktów resource-lists: nazwa i wpisy.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ResourceList {
    pub name: String,
    pub entries: Vec<ResourceListEntry>,
}

impl ResourceList {
    pub fn new(name: &str, entries: Vec<ResourceListEntry>) -> Self {
        ResourceList {
            name: name.to_string(),
            entries,
        }
    }
}

/// Listy kontaktów -> XML resource-lists (RFC 4826). Nazwy
/// i URI są escapowane.
pub fn build_resource_lists_xml(lists: &[ResourceList]) -> String {
    let mut xml = String::new();
    xml.push_str("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n");
    xml.push_str(&format!(
        "<resource-lists xmlns=\"{NS_RESOURCE_LISTS}\">\n"
    ));
    for list in lists {
        xml.push_str(&format!(
            "  <list name=\"{}\">\n",
            escape_xml_attr(&list.name)
        ));
        for entry in &list.entries {
            if entry.display_name.is_empty() {
                xml.push_str(&format!(
                    "    <entry uri=\"{}\"/>\n",
                    escape_xml_attr(&entry.uri)
                ));
            } else {
                xml.push_str(&format!(
                    "    <entry uri=\"{}\"><display-name>{}\
                     </display-name></entry>\n",
                    escape_xml_attr(&entry.uri),
                    escape_xml_text(&entry.display_name)
                ));
            }
        }
        xml.push_str("  </list>\n");
    }
    xml.push_str("</resource-lists>\n");
    xml
}

/// XML resource-lists -> listy kontaktów (nazwa, wpisy uri).
/// Wpisy bez `uri` są pomijane, jak w xcap.py.
pub fn parse_resource_lists_xml(
    xml: &str,
) -> Result<Vec<ResourceList>, XcapError> {
    let tokens = parse_document(xml, "resource-lists", "resource-lists")?;
    let mut lists: Vec<ResourceList> = Vec::new();
    let mut stack: Vec<String> = Vec::new();
    let mut current_list: Option<ResourceList> = None;
    let mut current_entry: Option<ResourceListEntry> = None;
    let mut in_display_name = false;
    for token in &tokens {
        match token {
            XmlToken::Start { local, attrs } => {
                let parent = stack.last().map(String::as_str);
                match (local.as_str(), parent) {
                    ("list", Some("resource-lists")) => {
                        current_list = Some(ResourceList::new(
                            attr_value(attrs, "name").unwrap_or(""),
                            Vec::new(),
                        ));
                    }
                    ("entry", Some("list")) => {
                        let uri =
                            attr_value(attrs, "uri").unwrap_or("");
                        current_entry = if uri.is_empty() {
                            None
                        } else {
                            Some(ResourceListEntry::new(uri, ""))
                        };
                    }
                    ("display-name", Some("entry")) => {
                        in_display_name = true;
                    }
                    _ => {}
                }
                stack.push(local.clone());
            }
            XmlToken::Text(text) => {
                if in_display_name
                    && stack.last().map(String::as_str)
                        == Some("display-name")
                {
                    if let Some(entry) = current_entry.as_mut() {
                        entry.display_name.push_str(text);
                    }
                }
            }
            XmlToken::End { local } => {
                stack.pop();
                match local.as_str() {
                    "display-name" => in_display_name = false,
                    "entry" => {
                        if let (Some(list), Some(entry)) = (
                            current_list.as_mut(),
                            current_entry.take(),
                        ) {
                            list.entries.push(entry);
                        } else {
                            current_entry = None;
                        }
                    }
                    "list" => {
                        if let Some(list) = current_list.take() {
                            lists.push(list);
                        }
                    }
                    _ => {}
                }
            }
        }
    }
    Ok(lists)
}

// ---------------------------------------------------------------------------
// pres-rules (RFC 5025) mapowane na friend+enabled
// ---------------------------------------------------------------------------

/// Reguły prezencji: allow tylko dla podanych URI (znajomi
/// friend+enabled), block dla pozostałych podanych URI.
/// URI spoza dokumentu nie ma reguły allow, więc obcy zawsze
/// dostaje odmowę przy sprawdzaniu ([`pres_rule_allows`]).
pub fn build_pres_rules_xml(
    allow_uris: &[String],
    block_uris: &[String],
) -> String {
    let mut xml = String::new();
    xml.push_str("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n");
    xml.push_str(&format!(
        "<ruleset xmlns=\"{NS_COMMON_POLICY}\" \
         xmlns:pr=\"{NS_PRES_RULES}\">\n"
    ));
    let mut counter = 0usize;
    for (action, uris) in [("allow", allow_uris), ("block", block_uris)]
    {
        for uri in uris {
            counter += 1;
            xml.push_str(&format!(
                "  <rule id=\"{action}-{counter}\">\n"
            ));
            xml.push_str("    <conditions><identity>");
            xml.push_str(&format!(
                "<one id=\"{}\"/>",
                escape_xml_attr(uri)
            ));
            xml.push_str("</identity></conditions>\n");
            xml.push_str(&format!(
                "    <actions><pr:sub-handling>{action}\
                 </pr:sub-handling></actions>\n"
            ));
            if action == "allow" {
                xml.push_str(
                    "    <transformations>\
                     <pr:provide-devices>all-devices\
                     </pr:provide-devices>\
                     <pr:provide-persons>all-persons\
                     </pr:provide-persons></transformations>\n",
                );
            }
            xml.push_str("  </rule>\n");
        }
    }
    xml.push_str("</ruleset>\n");
    xml
}

/// XML pres-rules -> mapa `{uri: "allow"|"block"}`. Block
/// wygrywa z allow dla tego samego URI (bezpieczniejsza
/// odmowa), reguły z inną akcją są pomijane, jak w xcap.py.
pub fn parse_pres_rules_xml(
    xml: &str,
) -> Result<BTreeMap<String, String>, XcapError> {
    let tokens = parse_document(xml, "ruleset", "pres-rules")?;
    let mut rules: BTreeMap<String, String> = BTreeMap::new();
    let mut stack: Vec<String> = Vec::new();
    let mut in_rule = false;
    let mut rule_uris: Vec<String> = Vec::new();
    let mut rule_action: Option<String> = None;
    let mut in_sub_handling = false;
    let mut sub_handling_text = String::new();
    for token in &tokens {
        match token {
            XmlToken::Start { local, attrs } => {
                let parent = stack.last().map(String::as_str);
                match local.as_str() {
                    "rule" if parent == Some("ruleset") => {
                        in_rule = true;
                        rule_uris.clear();
                        rule_action = None;
                    }
                    "one" if in_rule => {
                        if let Some(id) = attr_value(attrs, "id") {
                            if !id.is_empty() {
                                rule_uris.push(id.to_string());
                            }
                        }
                    }
                    "sub-handling" if in_rule => {
                        in_sub_handling = true;
                        sub_handling_text.clear();
                    }
                    _ => {}
                }
                stack.push(local.clone());
            }
            XmlToken::Text(text) => {
                if in_sub_handling
                    && stack.last().map(String::as_str)
                        == Some("sub-handling")
                {
                    sub_handling_text.push_str(text);
                }
            }
            XmlToken::End { local } => {
                stack.pop();
                match local.as_str() {
                    "sub-handling" if in_rule => {
                        in_sub_handling = false;
                        rule_action = Some(
                            sub_handling_text
                                .trim()
                                .to_lowercase(),
                        );
                    }
                    "rule" if in_rule => {
                        in_rule = false;
                        if let Some(action) = rule_action.take() {
                            if action == "allow" || action == "block"
                            {
                                for uri in rule_uris.drain(..) {
                                    if rules.get(&uri).map(
                                        String::as_str,
                                    ) != Some("block")
                                    {
                                        rules.insert(uri, action.clone());
                                    }
                                }
                            } else {
                                rule_uris.clear();
                            }
                        } else {
                            rule_uris.clear();
                        }
                    }
                    _ => {}
                }
            }
        }
    }
    Ok(rules)
}

/// Czy reguły pozwalają danemu URI widzieć dostępność
/// (jak `pres_rule_allows` w xcap.py, dokładne dopasowanie
/// URI). Obcy (brak reguły) = odmowa.
pub fn pres_rule_allows(
    rules: &BTreeMap<String, String>,
    uri: &str,
) -> bool {
    rules.get(uri).map(String::as_str) == Some("allow")
}

/// Porównanie tożsamości bez prefiksu `sip:`/`xcap:`, domena
/// małymi literami (jak `normalizeIdentity` w Node).
/// Odcina prefiks `sip:`/`xcap:` bez względu na wielkość
/// liter, jeśli występuje.
fn strip_sip_xcap_prefix(text: &str) -> &str {
    let lowered = text.to_lowercase();
    if lowered.starts_with("sip:") {
        &text[4..]
    } else if lowered.starts_with("xcap:") {
        &text[5..]
    } else {
        text
    }
}

fn normalize_identity(identity: &str) -> String {
    let text = identity.trim();
    let bare = strip_sip_xcap_prefix(text);
    match bare.rsplit_once('@') {
        Some((user, domain)) if !user.is_empty() => {
            format!("{user}@{}", domain.to_lowercase())
        }
        _ => bare.to_string(),
    }
}

/// Akcja pres-rules dla tożsamości po normalizacji
/// tożsamości; brak reguły = odmowa (`block`), a block
/// wygrywa z allow przy sprzecznych regułach (jak
/// `evaluatePresRules` w Node).
pub fn evaluate_pres_rules(
    rules: &BTreeMap<String, String>,
    identity: &str,
) -> &'static str {
    let wanted = normalize_identity(identity);
    let mut result = "block";
    for (uri, action) in rules {
        if normalize_identity(uri) != wanted {
            continue;
        }
        if action == "block" {
            return "block";
        }
        if action == "allow" {
            result = "allow";
        }
    }
    result
}

/// Czy tożsamość może widzieć prezencję: reguła allow ORAZ —
/// gdy podano książkę — wpis friend+enabled w książce
/// (jak `presRulesAllow` w Node). Samo allow z serwera dla
/// obcego nie wystarcza: tożsamość spoza książki zawsze
/// dostaje odmowę, tak samo kontakt bez połączenia,
/// wyłączony i zablokowany.
pub fn pres_rules_allow(
    rules: &BTreeMap<String, String>,
    identity: &str,
    book: Option<&AddressBook>,
) -> bool {
    if evaluate_pres_rules(rules, identity) != "allow" {
        return false;
    }
    let Some(book) = book else {
        return true;
    };
    let wanted = normalize_identity(identity);
    for user in book.users.values() {
        let uri = uri_for_user(user);
        let candidates = [
            Some(user.id.as_str()),
            user.network_id.as_deref(),
            uri.as_deref(),
        ];
        if candidates
            .into_iter()
            .flatten()
            .any(|candidate| normalize_identity(candidate) == wanted)
        {
            return user.can_connect();
        }
    }
    // Tożsamość spoza książki: obcy, odmowa mimo reguły allow.
    false
}

/// URI SIP użytkownika z książki adresowej: `network_id`
/// `sip:...` daje ten adres, `xcap:...` daje `sip:...` z tą
/// samą częścią `uzytkownik@domena`. Inne typy ID nie mają
/// reprezentacji SIP/XCAP i zwracają `None` (jak
/// `uri_for_user` w xcap.py).
pub fn uri_for_user(user: &User) -> Option<String> {
    let network_id = user.network_id.as_deref()?;
    if network_id.starts_with("sip:") {
        Some(network_id.to_string())
    } else if let Some(rest) = network_id.strip_prefix("xcap:") {
        Some(format!("sip:{rest}"))
    } else {
        None
    }
}

/// `(allow_uris, block_uris)` z użytkowników książki: allow
/// tylko dla friend+enabled z adresem `sip:`/`xcap:`, block
/// dla reszty użytkowników z takim adresem. Obcy spoza
/// książki nie mają reguły allow, więc zawsze dostają
/// odmowę (jak `pres_rules_from_users` w xcap.py).
pub fn pres_rules_from_users(
    users: &[&User],
) -> (Vec<String>, Vec<String>) {
    let mut allow = Vec::new();
    let mut block = Vec::new();
    for user in users {
        if let Some(uri) = uri_for_user(user) {
            if user.can_connect() {
                allow.push(uri);
            } else {
                block.push(uri);
            }
        }
    }
    (allow, block)
}

/// `(allow_uris, block_uris)` wprost z książki adresowej
/// (bez właściciela): allow tylko friend+enabled.
pub fn pres_rules_from_address_book(
    book: &AddressBook,
) -> (Vec<String>, Vec<String>) {
    let users: Vec<&User> = book.users.values().collect();
    pres_rules_from_users(&users)
}

/// Lista kontaktów XCAP z użytkowników książki z adresem
/// `sip:`/`xcap:` (nazwa wyświetlana + URI), jak
/// `resource_list_from_users` w xcap.py.
pub fn resource_list_from_users(
    users: &[&User],
    name: &str,
) -> ResourceList {
    let entries = users
        .iter()
        .filter_map(|user| {
            uri_for_user(user).map(|uri| {
                ResourceListEntry::new(&uri, &user.display_name)
            })
        })
        .collect();
    ResourceList::new(name, entries)
}

/// Lista kontaktów `friends` wprost z książki adresowej
/// (bez właściciela).
pub fn resource_list_from_address_book(
    book: &AddressBook,
) -> ResourceList {
    let users: Vec<&User> = book.users.values().collect();
    resource_list_from_users(&users, "friends")
}

// ---------------------------------------------------------------------------
// Klient XCAP
// ---------------------------------------------------------------------------

/// Klient XCAP dla jednego użytkownika, z wstrzykniętym
/// transportem.
///
/// Włączenie tylko świadomą konfiguracją: adres serwera
/// (`server_url`, XCAP Root URI http/https) i użytkownik
/// (`user`: `armani@example.org`, `xcap:armani@example.org`
/// albo `sip:armani@example.org`), parametry konstruktora
/// albo zmienne środowiskowe `COMMUNICATOR_XCAP_URL`
/// i `COMMUNICATOR_XCAP_USER` ([`XcapClient::from_env`]).
/// Bez obu klient jest wyłączony ([`XcapClient::enabled`]
/// zwraca `false`) i każda operacja zgłasza
/// [`XcapError::Disabled`] bez wywoływania transportu.
/// Przy kompletnej, ale nieprawidłowej konfiguracji
/// konstruktor zgłasza [`XcapError::InvalidConfig`], jak
/// w Node; użytkownik jest walidowany tą samą regułą co typ
/// ID `xcap:` (domena małymi literami, maks. 45 znaków).
#[derive(Debug)]
pub struct XcapClient<T: XcapTransport> {
    server_url: Option<String>,
    user: Option<String>,
    transport: T,
    etags: BTreeMap<String, String>,
}

impl<T: XcapTransport> XcapClient<T> {
    /// Klient z jawną konfiguracją i wstrzykniętym
    /// transportem. Brak `server_url` albo `user` (albo
    /// pusty string) = klient wyłączony.
    pub fn new(
        server_url: Option<&str>,
        user: Option<&str>,
        transport: T,
    ) -> Result<Self, XcapError> {
        let root = server_url.map(str::trim).filter(|v| !v.is_empty());
        let raw_user = user.map(str::trim).filter(|v| !v.is_empty());
        let (Some(root), Some(raw_user)) = (root, raw_user) else {
            return Ok(XcapClient {
                server_url: None,
                user: None,
                transport,
                etags: BTreeMap::new(),
            });
        };
        let server_url = validate_server_url(root)?;
        let bare = strip_sip_xcap_prefix(raw_user);
        let user_id =
            normalize_network_id(&format!("xcap:{bare}")).map_err(
                |_| {
                    XcapError::InvalidConfig(format!(
                        "Nieprawidłowy użytkownik XCAP: \
                         {raw_user:?}. Podaj \
                         uzytkownik@domena."
                    ))
                },
            )?;
        let user = user_id
            .strip_prefix("xcap:")
            .unwrap_or(&user_id)
            .to_string();
        Ok(XcapClient {
            server_url: Some(server_url),
            user: Some(user),
            transport,
            etags: BTreeMap::new(),
        })
    }

    /// Klient wyłączony (brak konfiguracji): operacje
    /// zgłaszają [`XcapError::Disabled`], transport nie jest
    /// wołany.
    pub fn disabled(transport: T) -> Self {
        XcapClient {
            server_url: None,
            user: None,
            transport,
            etags: BTreeMap::new(),
        }
    }

    /// Klient z konfiguracją ze zmiennych środowiskowych
    /// `COMMUNICATOR_XCAP_URL` i `COMMUNICATOR_XCAP_USER`;
    /// bez obu wyłączony.
    pub fn from_env(transport: T) -> Result<Self, XcapError> {
        let url = std::env::var(ENV_XCAP_URL).ok();
        let user = std::env::var(ENV_XCAP_USER).ok();
        XcapClient::new(url.as_deref(), user.as_deref(), transport)
    }

    /// Czy klient ma kompletną konfigurację (URL serwera
    /// + użytkownik).
    pub fn enabled(&self) -> bool {
        self.server_url.is_some() && self.user.is_some()
    }

    /// Adres serwera XCAP (bez końcowych `/`), jeśli
    /// skonfigurowany.
    pub fn server_url(&self) -> Option<&str> {
        self.server_url.as_deref()
    }

    /// Użytkownik XCAP jako `uzytkownik@domena`, jeśli
    /// skonfigurowany.
    pub fn user(&self) -> Option<&str> {
        self.user.as_deref()
    }

    /// Użytkownik XCAP jako ID `xcap:uzytkownik@domena`,
    /// jeśli skonfigurowany.
    pub fn user_id(&self) -> Option<String> {
        self.user.as_deref().map(|user| format!("xcap:{user}"))
    }

    /// Wstrzyknięty transport (np. żeby sprawdzić wywołania
    /// transportu pamięciowego w testach).
    pub fn transport(&self) -> &T {
        &self.transport
    }

    /// Wstrzyknięty transport mutowalnie.
    pub fn transport_mut(&mut self) -> &mut T {
        &mut self.transport
    }

    /// Oddaje transport i niszczy klienta.
    pub fn into_transport(self) -> T {
        self.transport
    }

    fn require_enabled(&self) -> Result<(&str, &str), XcapError> {
        match (self.server_url.as_deref(), self.user.as_deref()) {
            (Some(server_url), Some(user)) => Ok((server_url, user)),
            _ => Err(XcapError::Disabled),
        }
    }

    /// URL dokumentu użytkownika:
    /// `{root}/{app}/users/{user}/index` (RFC 4825).
    /// Użytkownik jest procentowo kodowany z zachowaniem `@`
    /// (jak `urllib.parse.quote(..., safe="@._-")` w xcap.py).
    pub fn document_url(
        &self,
        application: &str,
    ) -> Result<String, XcapError> {
        let (server_url, user) = self.require_enabled()?;
        let segment_ok = !application.is_empty()
            && application
                .chars()
                .next()
                .is_some_and(|c| c.is_ascii_alphanumeric())
            && application.chars().all(|c| {
                c.is_ascii_alphanumeric()
                    || matches!(c, '.' | '_' | '-')
            });
        if !segment_ok {
            return Err(XcapError::InvalidConfig(format!(
                "Nieprawidłowy segment URI XCAP: {application:?}."
            )));
        }
        Ok(format!(
            "{server_url}/{application}/users/{}/index",
            quote_user(user)
        ))
    }

    /// GET dokumentu; `None`, gdy serwer zwraca 404.
    pub fn get_document(
        &mut self,
        application: &str,
    ) -> Result<Option<String>, XcapError> {
        self.require_enabled()?;
        let url = self.document_url(application)?;
        let headers =
            vec![("Accept".to_string(), "application/xml".to_string())];
        let response =
            self.transport.request("GET", &url, None, &headers)?;
        if response.status == 404 {
            self.etags.remove(&url);
            return Ok(None);
        }
        if response.status != 200 {
            return Err(XcapError::Http {
                status: response.status,
                message: format!(
                    "Serwer XCAP zwrócił {} przy odczycie \
                     {application}.",
                    response.status
                ),
            });
        }
        if let Some(etag) = response.header("ETag") {
            self.etags.insert(url, etag.to_string());
        }
        Ok(Some(response.body_text()?))
    }

    /// PUT dokumentu z If-Match, jeśli znamy ETag. Zwraca
    /// nowy ETag albo `None`. 412 = [`XcapError::Conflict`],
    /// bez nadpisywania po cichu i bez ponawiania.
    pub fn put_document(
        &mut self,
        application: &str,
        xml_text: &str,
        content_type: &str,
    ) -> Result<Option<String>, XcapError> {
        self.require_enabled()?;
        let url = self.document_url(application)?;
        let mut headers = vec![(
            "Content-Type".to_string(),
            content_type.to_string(),
        )];
        if let Some(etag) = self.etags.get(&url) {
            headers.push(("If-Match".to_string(), etag.clone()));
        }
        let response = self.transport.request(
            "PUT",
            &url,
            Some(xml_text.as_bytes()),
            &headers,
        )?;
        if response.status == 412 {
            return Err(XcapError::Conflict(application.to_string()));
        }
        if !matches!(response.status, 200 | 201 | 204) {
            return Err(XcapError::Http {
                status: response.status,
                message: format!(
                    "Serwer XCAP zwrócił {} przy zapisie \
                     {application}.",
                    response.status
                ),
            });
        }
        let etag = response.header("ETag").map(str::to_string);
        match &etag {
            Some(etag) => {
                self.etags.insert(url, etag.clone());
            }
            None => {
                self.etags.remove(&url);
            }
        }
        Ok(etag)
    }

    // -- resource-lists ------------------------------------------------

    /// Listy kontaktów z serwera; brak dokumentu = `None`.
    pub fn get_resource_lists(
        &mut self,
    ) -> Result<Option<Vec<ResourceList>>, XcapError> {
        match self.get_document(RESOURCE_LISTS_APP)? {
            None => Ok(None),
            Some(xml) => Ok(Some(parse_resource_lists_xml(&xml)?)),
        }
    }

    /// Jawny zapis listy kontaktów na wskazany serwer.
    pub fn put_resource_lists(
        &mut self,
        lists: &[ResourceList],
    ) -> Result<Option<String>, XcapError> {
        self.put_document(
            RESOURCE_LISTS_APP,
            &build_resource_lists_xml(lists),
            RESOURCE_LISTS_CONTENT_TYPE,
        )
    }

    // -- pres-rules ------------------------------------------------------

    /// Reguły prezencji z serwera; brak dokumentu = `None`.
    pub fn get_pres_rules(
        &mut self,
    ) -> Result<Option<BTreeMap<String, String>>, XcapError> {
        match self.get_document(PRES_RULES_APP)? {
            None => Ok(None),
            Some(xml) => Ok(Some(parse_pres_rules_xml(&xml)?)),
        }
    }

    /// Jawny zapis reguł prezencji: allow tylko dla podanych
    /// URI (friend+enabled), block dla pozostałych podanych.
    pub fn put_pres_rules(
        &mut self,
        allow_uris: &[String],
        block_uris: &[String],
    ) -> Result<Option<String>, XcapError> {
        self.put_document(
            PRES_RULES_APP,
            &build_pres_rules_xml(allow_uris, block_uris),
            PRES_RULES_CONTENT_TYPE,
        )
    }

    /// Jawny zapis pres-rules z użytkowników książki: allow
    /// tylko friend+enabled z adresem `sip:`/`xcap:`.
    pub fn put_pres_rules_from_users(
        &mut self,
        users: &[&User],
    ) -> Result<Option<String>, XcapError> {
        let (allow, block) = pres_rules_from_users(users);
        self.put_pres_rules(&allow, &block)
    }

    /// Jawny zapis pres-rules wprost z książki adresowej:
    /// allow tylko friend+enabled.
    pub fn put_pres_rules_from_address_book(
        &mut self,
        book: &AddressBook,
    ) -> Result<Option<String>, XcapError> {
        let (allow, block) = pres_rules_from_address_book(book);
        self.put_pres_rules(&allow, &block)
    }

    /// Czy dany URI może widzieć dostępność wg reguł
    /// z serwera. Brak dokumentu albo brak reguły allow
    /// (obcy) = odmowa. Samo allow z serwera nie omija
    /// książki — do decyzji o połączeniu/prezencji wobec
    /// książki służy [`XcapClient::check_pres_rule_with_book`].
    pub fn check_pres_rule(
        &mut self,
        uri: &str,
    ) -> Result<bool, XcapError> {
        match self.get_pres_rules()? {
            None => Ok(false),
            Some(rules) => Ok(pres_rule_allows(&rules, uri)),
        }
    }

    /// Czy tożsamość może widzieć prezencję: reguła allow
    /// z serwera ORAZ wpis friend+enabled w książce.
    /// Serwerowy allow dla obcego (spoza książki) daje
    /// odmowę, tak samo allow dla kontaktu/wyłączonego/
    /// zablokowanego.
    pub fn check_pres_rule_with_book(
        &mut self,
        identity: &str,
        book: &AddressBook,
    ) -> Result<bool, XcapError> {
        match self.get_pres_rules()? {
            None => Ok(false),
            Some(rules) => {
                Ok(pres_rules_allow(&rules, identity, Some(book)))
            }
        }
    }
}

/// Walidacja adresu serwera: http/https, niepusty host, bez
/// białych znaków; końcowe `/` odcinane. To celowo prosta
/// walidacja rdzenia (bez parsera URL z crates), jak
/// odpowiednik sprawdzenia schematu w Node.
fn validate_server_url(root: &str) -> Result<String, XcapError> {
    let invalid = || {
        XcapError::InvalidConfig(format!(
            "Nieprawidłowy URL serwera XCAP: {root:?}. \
             Podaj adres http/https, np. \
             https://xcap.example.org/xcap-root."
        ))
    };
    if root.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err(invalid());
    }
    let rest = root
        .strip_prefix("http://")
        .or_else(|| root.strip_prefix("https://"))
        .ok_or_else(invalid)?;
    let host = rest
        .split(['/', '?', '#'])
        .next()
        .unwrap_or("");
    // Host może mieć port (host:8080) albo być IPv6 w
    // nawiasach; pusta część przed portem to błąd.
    let host_name = if let Some(bracketed) = host.strip_prefix('[') {
        bracketed.split(']').next().unwrap_or("")
    } else {
        host.split(':').next().unwrap_or("")
    };
    if host_name.is_empty() {
        return Err(invalid());
    }
    Ok(root.trim_end_matches('/').to_string())
}

/// Procentowe kodowanie użytkownika do URL dokumentu:
/// bezpieczne są znaki alfanumeryczne i `@._-~`, reszta
/// jako `%XX` z bajtów UTF-8.
fn quote_user(user: &str) -> String {
    let mut out = String::with_capacity(user.len());
    for byte in user.bytes() {
        let ch = byte as char;
        if ch.is_ascii_alphanumeric()
            || matches!(ch, '@' | '.' | '_' | '-' | '~')
        {
            out.push(ch);
        } else {
            out.push_str(&format!("%{byte:02X}"));
        }
    }
    out
}
