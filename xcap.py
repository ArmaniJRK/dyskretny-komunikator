#!/usr/bin/env python3
"""
Klient XCAP (XML Configuration Access Protocol, RFC 4825).

XCAP przechowuje na serwerze użytkownika dokumenty XML, m.in.:
  - resource-lists (RFC 4826): listy kontaktów,
  - pres-rules (RFC 5025): reguły autoryzacji prezencji, czyli
    kto może widzieć dostępność użytkownika.

ZASADY PRYWATNOŚCI:
    Domyślnie WYŁĄCZONE. Bez świadomej konfiguracji przez
    użytkownika (adres serwera XCAP + użytkownik XCAP, parametry
    konstruktora albo zmienne środowiskowe COMMUNICATOR_XCAP_URL
    i COMMUNICATOR_XCAP_USER) klient jest nieaktywny i nic nie
    wysyła. Nie ma żadnej synchronizacji w tle: lista kontaktów
    i reguły wychodzą na serwer tylko przy jawnym wywołaniu
    put_* przez użytkownika, i tylko na serwer przez niego
    wskazany. Moduł nie używa telemetrii. Podpięta bramka zgody
    nadawcy (sender_consent.py, kategoria xcap) dodatkowo wymaga
    świadomego włączenia kategorii; zgoda wylacz blokuje każdy
    GET/PUT bez wywołania transportu.

Transport jest wstrzykiwany:
  - InMemoryXcapTransport: dict URL -> XML (testy/offline),
  - HttpXcapTransport: HTTP przez urllib (bez nowych zależności).

ETag: klient pamięta ETag z odpowiedzi GET/PUT i wysyła go jako
If-Match przy kolejnym PUT tego samego dokumentu. Konflikt
(412 Precondition Failed) zgłasza XcapConflictError i niczego
nie nadpisuje po cichu.

Uwaga: prawdziwy serwer IMS/XCAP nie był testowany; testy działają
na transporcie pamięciowym/fałszywym.
"""

from __future__ import annotations

import os
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

ENV_XCAP_URL = "COMMUNICATOR_XCAP_URL"
ENV_XCAP_USER = "COMMUNICATOR_XCAP_USER"

RESOURCE_LISTS_APP = "resource-lists"
PRES_RULES_APP = "pres-rules"
RESOURCE_LISTS_CONTENT_TYPE = "application/resource-lists+xml"
PRES_RULES_CONTENT_TYPE = "application/auth-policy+xml"

_NS_RESOURCE_LISTS = "urn:ietf:params:xml:ns:resource-lists"
_NS_COMMON_POLICY = "urn:ietf:params:xml:ns:common-policy"
_NS_PRES_RULES = "urn:ietf:params:xml:ns:pres-rules"
_MAX_XML_BYTES = 1_000_000


class XcapError(Exception):
    """Błąd klienta XCAP (transport, HTTP albo XML)."""


class XcapDisabledError(XcapError):
    """XCAP nie jest skonfigurowany: klient wyłączony, nic nie wysyła."""


class XcapConflictError(XcapError):
    """412: dokument zmienił się na serwerze (ETag/If-Match)."""


# ---------------------------------------------------------------------------
# Transport (wstrzykiwany)
# ---------------------------------------------------------------------------

@dataclass
class XcapResponse:
    status: int
    body: bytes = b""
    headers: dict = field(default_factory=dict)

    def header(self, name: str) -> str | None:
        for key, value in self.headers.items():
            if key.lower() == name.lower():
                return value
        return None


class InMemoryXcapTransport:
    """Transport pamięciowy: dict URL -> (XML, ETag). Do testów
    i pracy offline; zapisuje listę wywołań w self.calls."""

    def __init__(self, documents: dict | None = None):
        self.documents: dict[str, tuple[bytes, str]] = {}
        self.calls: list[tuple[str, str]] = []
        self._counter = 0
        for url, body in (documents or {}).items():
            self._store(url, body if isinstance(body, bytes)
                        else body.encode("utf-8"))

    def _store(self, url: str, body: bytes) -> str:
        self._counter += 1
        etag = f'"{self._counter}"'
        self.documents[url] = (body, etag)
        return etag

    def request(self, method: str, url: str,
                body: bytes | None = None,
                headers: dict | None = None) -> XcapResponse:
        headers = headers or {}
        self.calls.append((method, url))
        if method == "GET":
            if url not in self.documents:
                return XcapResponse(404)
            data, etag = self.documents[url]
            return XcapResponse(200, data, {"ETag": etag})
        if method == "PUT":
            if_match = headers.get("If-Match")
            current = self.documents.get(url)
            if if_match is not None and (
                    current is None or current[1] != if_match):
                return XcapResponse(412)
            etag = self._store(url, body or b"")
            return XcapResponse(201 if current is None else 200,
                                b"", {"ETag": etag})
        if method == "DELETE":
            if url not in self.documents:
                return XcapResponse(404)
            del self.documents[url]
            return XcapResponse(200)
        return XcapResponse(405)


class HttpXcapTransport:
    """Transport HTTP przez urllib. Dodatkowe nagłówki (np.
    Authorization) podaje świadomie użytkownik; moduł sam nie
    zbiera żadnych danych logowania."""

    def __init__(self, timeout: float = 10.0,
                 headers: dict | None = None):
        self.timeout = timeout
        self.headers = dict(headers or {})

    def request(self, method: str, url: str,
                body: bytes | None = None,
                headers: dict | None = None) -> XcapResponse:
        merged = {**self.headers, **(headers or {})}
        request = urllib.request.Request(
            url, data=body, method=method, headers=merged)
        try:
            with urllib.request.urlopen(
                    request, timeout=self.timeout) as response:
                return XcapResponse(
                    response.status, response.read(),
                    dict(response.headers.items()))
        except urllib.error.HTTPError as exc:
            return XcapResponse(
                exc.code, exc.read() if exc.fp else b"",
                dict(exc.headers.items()) if exc.headers else {})
        except (urllib.error.URLError, OSError) as exc:
            raise XcapError(
                f"Błąd połączenia z serwerem XCAP: {exc}") from exc


# ---------------------------------------------------------------------------
# resource-lists (RFC 4826)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ResourceListEntry:
    uri: str
    display_name: str = ""


@dataclass(frozen=True)
class ResourceList:
    name: str
    entries: tuple[ResourceListEntry, ...] = ()


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_xml(xml_text: str | bytes) -> ET.Element:
    data = (xml_text.encode("utf-8") if isinstance(xml_text, str)
            else xml_text)
    if len(data) > _MAX_XML_BYTES:
        raise XcapError("Dokument XCAP za duży (limit 1 MB).")
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise XcapError(f"Nieprawidłowy XML z serwera XCAP: {exc}") \
            from exc


def build_resource_lists_xml(lists) -> str:
    """Listy kontaktów -> XML resource-lists (RFC 4826).
    Nazwy i URI są escapowane przez ElementTree."""
    ET.register_namespace("", _NS_RESOURCE_LISTS)
    root = ET.Element(f"{{{_NS_RESOURCE_LISTS}}}resource-lists")
    for resource_list in lists:
        list_element = ET.SubElement(
            root, f"{{{_NS_RESOURCE_LISTS}}}list",
            {"name": resource_list.name})
        for entry in resource_list.entries:
            entry_element = ET.SubElement(
                list_element, f"{{{_NS_RESOURCE_LISTS}}}entry",
                {"uri": entry.uri})
            if entry.display_name:
                name_element = ET.SubElement(
                    entry_element,
                    f"{{{_NS_RESOURCE_LISTS}}}display-name")
                name_element.text = entry.display_name
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def parse_resource_lists_xml(xml_text: str | bytes) -> list[ResourceList]:
    """XML resource-lists -> listy kontaktów (nazwa, wpisy uri)."""
    root = _parse_xml(xml_text)
    if _local_name(root.tag) != "resource-lists":
        raise XcapError("Dokument XCAP nie jest resource-lists.")
    lists = []
    for list_element in root:
        if _local_name(list_element.tag) != "list":
            continue
        entries = []
        for entry_element in list_element:
            if _local_name(entry_element.tag) != "entry":
                continue
            uri = entry_element.get("uri", "")
            if not uri:
                continue
            display_name = ""
            for child in entry_element:
                if _local_name(child.tag) == "display-name":
                    display_name = child.text or ""
            entries.append(ResourceListEntry(uri, display_name))
        lists.append(ResourceList(
            list_element.get("name", ""), tuple(entries)))
    return lists


# ---------------------------------------------------------------------------
# pres-rules (RFC 5025) mapowane na friend+enabled
# ---------------------------------------------------------------------------

def build_pres_rules_xml(allow_uris, block_uris=()) -> str:
    """
    Reguły prezencji: allow tylko dla podanych URI (znajomi
    friend+enabled), block dla pozostałych podanych URI.
    URI spoza dokumentu nie ma reguły allow, więc obcy zawsze
    dostaje odmowę przy sprawdzaniu (pres_rule_allows).
    """
    ET.register_namespace("", _NS_COMMON_POLICY)
    ET.register_namespace("pr", _NS_PRES_RULES)
    root = ET.Element(f"{{{_NS_COMMON_POLICY}}}ruleset")
    counter = 0
    for action, uris in (("allow", allow_uris),
                         ("block", block_uris)):
        for uri in uris:
            counter += 1
            rule = ET.SubElement(
                root, f"{{{_NS_COMMON_POLICY}}}rule",
                {"id": f"{action}-{counter}"})
            conditions = ET.SubElement(
                rule, f"{{{_NS_COMMON_POLICY}}}conditions")
            identity = ET.SubElement(
                conditions, f"{{{_NS_COMMON_POLICY}}}identity")
            ET.SubElement(identity,
                          f"{{{_NS_COMMON_POLICY}}}one",
                          {"id": uri})
            actions = ET.SubElement(
                rule, f"{{{_NS_COMMON_POLICY}}}actions")
            handling = ET.SubElement(
                actions, f"{{{_NS_PRES_RULES}}}sub-handling")
            handling.text = action
            if action == "allow":
                transformations = ET.SubElement(
                    rule, f"{{{_NS_COMMON_POLICY}}}transformations")
                devices = ET.SubElement(
                    transformations,
                    f"{{{_NS_PRES_RULES}}}provide-devices")
                devices.text = "all-devices"
                persons = ET.SubElement(
                    transformations,
                    f"{{{_NS_PRES_RULES}}}provide-persons")
                persons.text = "all-persons"
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def parse_pres_rules_xml(xml_text: str | bytes) -> dict[str, str]:
    """XML pres-rules -> {uri: 'allow'|'block'}. Block wygrywa
    z allow dla tego samego URI (bezpieczniejsza odmowa)."""
    root = _parse_xml(xml_text)
    if _local_name(root.tag) != "ruleset":
        raise XcapError("Dokument XCAP nie jest pres-rules.")
    rules: dict[str, str] = {}
    for rule in root:
        if _local_name(rule.tag) != "rule":
            continue
        action = None
        uris = []
        for element in rule.iter():
            name = _local_name(element.tag)
            if name == "one" and element.get("id"):
                uris.append(element.get("id"))
            elif name == "sub-handling" and element.text:
                action = element.text.strip().lower()
        if action not in ("allow", "block"):
            continue
        for uri in uris:
            if rules.get(uri) != "block":
                rules[uri] = action
    return rules


def pres_rule_allows(rules, uri: str) -> bool:
    """Czy reguły (dict albo XML) pozwalają danemu URI widzieć
    dostępność. Obcy (brak reguły) = odmowa."""
    if isinstance(rules, (str, bytes)):
        rules = parse_pres_rules_xml(rules)
    return rules.get(uri) == "allow"


def uri_for_user(user) -> str | None:
    """
    URI SIP użytkownika z książki adresowej (duck typing):
    network_id sip:... daje ten adres, xcap:... daje sip:...
    z tą samą częścią użytkownika@domena. Inne typy ID nie mają
    reprezentacji SIP/XCAP i zwracają None.
    """
    network_id = getattr(user, "network_id", None) or ""
    if network_id.startswith("sip:"):
        return network_id
    if network_id.startswith("xcap:"):
        return "sip:" + network_id[len("xcap:"):]
    return None


def _is_friend_enabled(user) -> bool:
    relation = getattr(user, "relation", None)
    relation_value = getattr(relation, "value", relation)
    return relation_value == "friend" and bool(
        getattr(user, "enabled", False))


def pres_rules_from_users(users) -> tuple[list[str], list[str]]:
    """
    (allow_uris, block_uris) z książki adresowej: allow tylko
    dla friend+enabled z adresem sip:/xcap:, block dla reszty
    użytkowników z takim adresem. Obcy spoza książki nie mają
    reguły allow, więc zawsze dostają odmowę.
    """
    allow, block = [], []
    for user in users:
        uri = uri_for_user(user)
        if uri is None:
            continue
        (allow if _is_friend_enabled(user) else block).append(uri)
    return allow, block


def resource_list_from_users(users, name: str = "friends"
                             ) -> ResourceList:
    """Lista kontaktów XCAP z użytkowników książki z adresem
    sip:/xcap: (nazwa wyświetlana + URI)."""
    entries = []
    for user in users:
        uri = uri_for_user(user)
        if uri is not None:
            entries.append(ResourceListEntry(
                uri, getattr(user, "display_name", "") or ""))
    return ResourceList(name, tuple(entries))


# ---------------------------------------------------------------------------
# Klient XCAP
# ---------------------------------------------------------------------------

class XcapClient:
    """
    Klient XCAP dla jednego użytkownika.

    Włączenie tylko świadomą konfiguracją:
        XcapClient(base_url="https://xcap.example.org/xcap-root",
                   user="armani@example.org")
    albo zmienne środowiskowe COMMUNICATOR_XCAP_URL i
    COMMUNICATOR_XCAP_USER. Bez obu klient jest wyłączony
    (enabled=False) i każda operacja zgłasza XcapDisabledError
    bez wywoływania transportu. user może mieć postać
    "armani@example.org", "xcap:armani@example.org" albo
    "sip:armani@example.org".
    """

    def __init__(self, base_url: str | None = None,
                 user: str | None = None, transport=None,
                 environ: dict | None = None,
                 sender_consent=None):
        # Bramka zgody nadawcy właściciela lokalnego (opcjonalna):
        # z bramką kategoria xcap musi być świadomie włączona.
        self._sender_consent = sender_consent
        environ = os.environ if environ is None else environ
        self.base_url = (base_url
                         or environ.get(ENV_XCAP_URL) or "").rstrip("/")
        raw_user = user or environ.get(ENV_XCAP_USER) or ""
        for prefix in ("xcap:", "sip:"):
            if raw_user.lower().startswith(prefix):
                raw_user = raw_user[len(prefix):]
                break
        self.user = raw_user.strip()
        self._etags: dict[str, str] = {}
        if transport is not None:
            self.transport = transport
        elif self.enabled:
            self.transport = HttpXcapTransport()
        else:
            self.transport = None

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.user)

    def document_url(self, application: str) -> str:
        """URL dokumentu użytkownika: {root}/{app}/users/{user}/index."""
        user = urllib.parse.quote(self.user, safe="@._-")
        return (f"{self.base_url}/{application}/users/{user}/index")

    def _require_enabled(self) -> None:
        if not self.enabled or self.transport is None:
            raise XcapDisabledError(
                "XCAP wyłączony: podaj świadomie adres serwera "
                f"({ENV_XCAP_URL}) i użytkownika XCAP "
                f"({ENV_XCAP_USER}). Nic nie zostało wysłane.")
        if self._sender_consent is not None:
            from sender_consent import CATEGORY_XCAP
            if not self._sender_consent.allows_automatic(
                    CATEGORY_XCAP):
                raise XcapDisabledError(
                    "XCAP zablokowany przez bramkę zgody nadawcy: "
                    "kategoria xcap nie jest włączona (zgoda wlacz). "
                    "Nic nie zostało wysłane.")

    def get_document(self, application: str) -> str | None:
        """GET dokumentu; None, gdy serwer zwraca 404."""
        self._require_enabled()
        url = self.document_url(application)
        response = self.transport.request(
            "GET", url, None, {"Accept": "application/xml"})
        if response.status == 404:
            self._etags.pop(url, None)
            return None
        if response.status != 200:
            raise XcapError(
                f"Serwer XCAP zwrócił {response.status} przy "
                f"odczycie {application}.")
        etag = response.header("ETag")
        if etag:
            self._etags[url] = etag
        return response.body.decode("utf-8")

    def put_document(self, application: str, xml_text: str,
                     content_type: str) -> str | None:
        """
        PUT dokumentu z If-Match, jeśli znamy ETag. Zwraca nowy
        ETag albo None. 412 = XcapConflictError, bez nadpisywania
        po cichu i bez ponawiania.
        """
        self._require_enabled()
        url = self.document_url(application)
        headers = {"Content-Type": content_type}
        if url in self._etags:
            headers["If-Match"] = self._etags[url]
        response = self.transport.request(
            "PUT", url, xml_text.encode("utf-8"), headers)
        if response.status == 412:
            raise XcapConflictError(
                f"Dokument {application} zmienił się na serwerze "
                "XCAP (konflikt ETag/412). Odczytaj go ponownie "
                "i zdecyduj świadomie; nic nie nadpisano.")
        if response.status not in (200, 201, 204):
            raise XcapError(
                f"Serwer XCAP zwrócił {response.status} przy "
                f"zapisie {application}.")
        etag = response.header("ETag")
        if etag:
            self._etags[url] = etag
        else:
            self._etags.pop(url, None)
        return etag

    # -- resource-lists ------------------------------------------------

    def get_resource_lists(self) -> list[ResourceList] | None:
        xml_text = self.get_document(RESOURCE_LISTS_APP)
        if xml_text is None:
            return None
        return parse_resource_lists_xml(xml_text)

    def put_resource_lists(self, lists) -> str | None:
        """Jawny zapis listy kontaktów na wskazany serwer."""
        return self.put_document(
            RESOURCE_LISTS_APP, build_resource_lists_xml(lists),
            RESOURCE_LISTS_CONTENT_TYPE)

    # -- pres-rules ------------------------------------------------------

    def get_pres_rules(self) -> dict[str, str] | None:
        xml_text = self.get_document(PRES_RULES_APP)
        if xml_text is None:
            return None
        return parse_pres_rules_xml(xml_text)

    def put_pres_rules(self, allow_uris, block_uris=()) -> str | None:
        """Jawny zapis reguł prezencji: allow tylko dla podanych
        URI (friend+enabled), block dla pozostałych podanych."""
        return self.put_document(
            PRES_RULES_APP,
            build_pres_rules_xml(allow_uris, block_uris),
            PRES_RULES_CONTENT_TYPE)

    def put_pres_rules_from_users(self, users) -> str | None:
        allow, block = pres_rules_from_users(users)
        return self.put_pres_rules(allow, block)

    def check_pres_rule(self, uri: str) -> bool:
        """Czy dany URI może widzieć dostępność. Brak dokumentu
        albo brak reguły allow (obcy) = odmowa."""
        rules = self.get_pres_rules()
        if rules is None:
            return False
        return pres_rule_allows(rules, uri)
