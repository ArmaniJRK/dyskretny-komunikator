#!/usr/bin/env python3
"""
Opcjonalna telemetria OpenTelemetry komunikatora.

Zasada prywatności (bezwzględna): w telemetrii NIE ma treści
myśli ani wiadomości, próbek głosu, nazw ani identyfikatorów
kontaktów, adresów IP ani identyfikatorów urządzeń. Dozwolone są
tylko: typ zdarzenia, wynik (ok/odrzucone/timeout/...), kanał
dostarczenia (sluchawki/v2k), tryb syntezy, źródło myśli
(typed/file/external), przedział długości tekstu, czasy i
liczniki. Egzekwuje to biała lista atrybutów w tym module:
nieznany klucz albo wartość spoza dozwolonego zbioru jest po
prostu odrzucana, więc treść nie ma jak trafić do spana nawet
przez pomyłkę wywołującego.

Telemetria jest domyślnie WYŁĄCZONA. Włącza ją świadomie
właściciel lokalnego systemu: flagą --telemetry albo zmienną środowiskową
COMMUNICATOR_TELEMETRY=1. Eksporter domyślnie jest konsolowy
(lokalny, bez sieci). Eksporter sieciowy OTLP działa tylko, gdy
użytkownik sam poda endpoint (flaga --telemetry-endpoint albo
zmienna COMMUNICATOR_TELEMETRY_ENDPOINT / standardowa
OTEL_EXPORTER_OTLP_ENDPOINT). Bez zainstalowanych pakietów
OpenTelemetry komunikator działa jak dotychczas (no-op), a
włączenie telemetrii kończy się tylko komunikatem o braku
biblioteki. Zależności: requirements-telemetry.txt (opcjonalne,
nie ma ich w głównym requirements.txt).
"""

from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from typing import Callable, Iterator

# Zmienne środowiskowe włączenia (świadoma decyzja użytkownika).
ENV_ENABLED = "COMMUNICATOR_TELEMETRY"
ENV_EXPORTER = "COMMUNICATOR_TELEMETRY_EXPORTER"    # console | otlp
ENV_ENDPOINT = "COMMUNICATOR_TELEMETRY_ENDPOINT"    # tylko OTLP
# Standardowa zmienna OpenTelemetry też jest honorowana jako
# endpoint podany przez użytkownika.
ENV_OTEL_ENDPOINT = "OTEL_EXPORTER_OTLP_ENDPOINT"

EXPORTER_CONSOLE = "console"
EXPORTER_OTLP = "otlp"
KNOWN_EXPORTERS = (EXPORTER_CONSOLE, EXPORTER_OTLP)

SERVICE_NAME = "dyskretny-komunikator"

# ---------------------------------------------------------------------------
# Biała lista atrybutów: jedyne klucze i wartości, jakie mogą
# trafić do telemetrii. Wszystko inne jest odrzucane.
# ---------------------------------------------------------------------------

_ALLOWED_STRING_VALUES: dict[str, frozenset[str]] = {
    "outcome": frozenset({
        "ok", "accepted", "rejected", "busy", "ringing", "ended",
        "queued", "sent", "delivered", "blocked", "fallback",
        "expired", "cleared", "timeout", "error", "duplicate",
        "spam", "muted", "unmuted", "selected", "unavailable",
    }),
    "channel": frozenset({"headphones", "v2k"}),
    "mode": frozenset({"cloned_voice", "piper_cloned_voice", "system_tts",
                       "text"}),
    "source": frozenset({"typed", "file", "external", "chatbot"}),
    "direction": frozenset({"out", "in", "local"}),
    "length_bucket": frozenset({
        "0", "1-10", "11-50", "51-200", "201-1000", "1000+",
    }),
}
_ALLOWED_NUMBER_KEYS = frozenset({
    "queue_size", "duration_ms", "count", "frame_count",
})
ALLOWED_ATTRIBUTE_KEYS = frozenset(
    set(_ALLOWED_STRING_VALUES) | _ALLOWED_NUMBER_KEYS)

# Typy zdarzeń: zamknięta lista nazw spanów/liczników.
KNOWN_EVENTS = frozenset({
    "call.initiate", "call.incoming", "call.accept", "call.reject",
    "call.end", "call.remote_accept", "call.remote_end",
    "thought.submit", "thought.queued", "thought.delivered",
    "thought.expired", "thought.cleared",
    "voice.synthesis", "voice.channel", "voice.delivery",
    "message.text", "chatbot.message", "rtt.frame",
})


def length_bucket(length: int) -> str:
    """Przedział długości tekstu zamiast dokładnej liczby znaków."""
    if length <= 0:
        return "0"
    if length <= 10:
        return "1-10"
    if length <= 50:
        return "11-50"
    if length <= 200:
        return "51-200"
    if length <= 1000:
        return "201-1000"
    return "1000+"


def sanitize_attributes(attributes: dict | None) -> dict:
    """Zostawia tylko atrybuty z białej listy, resztę odrzuca.

    To jest egzekwowanie zasady prywatności: treść myśli,
    wiadomość, nazwa kontaktu, adres IP czy identyfikator
    urządzenia nie przejdą, bo nie ma ich na liście kluczy,
    a wartości tekstowe muszą należeć do zamkniętych zbiorów.
    """
    clean: dict = {}
    for key, value in (attributes or {}).items():
        if key in _ALLOWED_STRING_VALUES:
            if isinstance(value, str) \
                    and value in _ALLOWED_STRING_VALUES[key]:
                clean[key] = value
        elif key in _ALLOWED_NUMBER_KEYS:
            if isinstance(value, bool):
                continue
            if isinstance(value, (int, float)):
                clean[key] = value
    return clean


def _env_flag(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


class Telemetry:
    """Fasada telemetrii: spany i licznik zdarzeń albo no-op.

    enabled=False (domyślnie) albo brak pakietów OpenTelemetry
    oznacza, że record()/span() nic nie robią i komunikator
    działa jak dotychczas. sink to opcjonalny odbiorca rekordów
    w pamięci (testy): dostaje dict {name, attributes,
    duration_ms} po sanityzacji atrybutów.
    """

    def __init__(self, *, enabled: bool = False,
                 exporter: str | None = None,
                 endpoint: str | None = None,
                 sink: Callable[[dict], None] | None = None,
                 span_exporter=None,
                 sender_consent=None) -> None:
        self.enabled = bool(enabled)
        # Bramka zgody nadawcy (sender_consent.py): telemetria to
        # transmisja automatyczna/w tle właściciela lokalnego.
        # enabled=True to jego świadome włączenie; podpięta bramka
        # po zgoda wylacz blokuje każdy zapis, zgoda wlacz wznawia
        # tylko przyszłe zdarzenia.
        self._sender_consent = sender_consent
        self.exporter = exporter
        self.endpoint = endpoint
        self.available = False   # czy SDK OpenTelemetry działa
        self.reason = "telemetria wyłączona (domyślnie)"
        self._sink = sink
        self._tracer = None
        self._counter = None
        self._providers: list = []
        self._lock = threading.Lock()
        if self.enabled and (sink is None or span_exporter is not None):
            self._setup(span_exporter=span_exporter)
        elif self.enabled:
            # Sam sink (testy): rekordy w pamięci, bez SDK i bez
            # eksportera konsolowego.
            self.reason = "telemetria włączona, odbiorca w pamięci"

    # -- konfiguracja ------------------------------------------------------

    def _setup(self, *, span_exporter=None) -> None:
        exporter_kind = (self.exporter or EXPORTER_CONSOLE).lower()
        if exporter_kind not in KNOWN_EXPORTERS:
            self.reason = (
                f"nieznany eksporter telemetrii: {self.exporter!r} "
                "(console albo otlp); telemetria wyłączona")
            return
        if exporter_kind == EXPORTER_OTLP and not self.endpoint \
                and span_exporter is None:
            # Sieć tylko na endpoint podany przez użytkownika.
            self.reason = (
                "eksporter OTLP bez endpointu użytkownika "
                "(--telemetry-endpoint albo "
                "COMMUNICATOR_TELEMETRY_ENDPOINT); "
                "telemetria wyłączona, nic nie wysyłam")
            return

        try:
            from opentelemetry import metrics, trace
            from opentelemetry.sdk.metrics import MeterProvider
            from opentelemetry.sdk.metrics.export import (
                ConsoleMetricExporter, PeriodicExportingMetricReader)
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import (
                ConsoleSpanExporter, SimpleSpanProcessor)
        except ImportError:
            self.reason = (
                "brak pakietów OpenTelemetry "
                "(pip install -r requirements-telemetry.txt); "
                "komunikator działa bez telemetrii")
            return

        # Resource wprost, bez domyślnych detektorów SDK: inaczej
        # doszedłby losowy service.instance.id, a identyfikatorów
        # urządzeń/instancji w telemetrii ma nie być.
        resource = Resource(attributes={"service.name": SERVICE_NAME})
        if span_exporter is not None:
            # Eksporter wstrzyknięty (testy: InMemorySpanExporter).
            chosen_span_exporter = span_exporter
            metric_reader = None
        elif exporter_kind == EXPORTER_OTLP:
            try:
                from opentelemetry.exporter.otlp.proto.http \
                    .trace_exporter import OTLPSpanExporter
                from opentelemetry.exporter.otlp.proto.http \
                    .metric_exporter import OTLPMetricExporter
            except ImportError:
                self.reason = (
                    "brak pakietu opentelemetry-exporter-otlp-proto-http "
                    "(pip install -r requirements-telemetry.txt); "
                    "telemetria wyłączona")
                return
            base = self.endpoint.rstrip("/")
            chosen_span_exporter = OTLPSpanExporter(
                endpoint=base + "/v1/traces")
            metric_reader = PeriodicExportingMetricReader(
                OTLPMetricExporter(endpoint=base + "/v1/metrics"),
                export_interval_millis=60_000)
        else:
            chosen_span_exporter = ConsoleSpanExporter()
            metric_reader = PeriodicExportingMetricReader(
                ConsoleMetricExporter(),
                export_interval_millis=60_000)

        tracer_provider = TracerProvider(resource=resource)
        tracer_provider.add_span_processor(
            SimpleSpanProcessor(chosen_span_exporter))
        # Własny provider zamiast globalnego: globalny da się
        # ustawić tylko raz na proces, a sesja ma własną
        # konfigurację telemetrii.
        self._tracer = tracer_provider.get_tracer(SERVICE_NAME)
        self._providers.append(tracer_provider)
        meter_provider = MeterProvider(
            resource=resource,
            metric_readers=[metric_reader] if metric_reader else [])
        self._providers.append(meter_provider)
        meter = meter_provider.get_meter(SERVICE_NAME)
        self._counter = meter.create_counter(
            "communicator.events",
            description="Zdarzenia komunikatora (tylko typ i wynik, "
                        "bez treści i bez kontaktów)")
        self.available = True
        self.exporter = exporter_kind
        self.reason = f"telemetria włączona, eksporter {exporter_kind}"

    def attach_sender_consent(self, gate) -> None:
        """Podpina bramkę zgody nadawcy sesji do telemetrii."""
        self._sender_consent = gate

    def _consent_allows(self) -> bool:
        gate = self._sender_consent
        if gate is None:
            # Sam enabled=True jest świadomym włączeniem właściciela.
            return True
        from sender_consent import CATEGORY_TELEMETRY
        return gate.allows_automatic(CATEGORY_TELEMETRY)

    # -- zapis zdarzeń -----------------------------------------------------

    @property
    def active(self) -> bool:
        """Czy zdarzenia są faktycznie zapisywane (też zgoda nadawcy)."""
        return (self.enabled and self._consent_allows()
                and (self.available or self._sink is not None))

    def record(self, event: str, outcome: str = "ok",
               **attributes) -> None:
        """Zapisuje zdarzenie: span + licznik, tylko białe atrybuty."""
        if not self.active or event not in KNOWN_EVENTS:
            return
        attrs = sanitize_attributes(
            {"outcome": outcome, **attributes})
        self._emit(event, attrs, duration_ms=None)

    @contextmanager
    def span(self, event: str, outcome: str = "ok",
             **attributes) -> Iterator[dict]:
        """Span z czasem trwania; wynik można zmienić w środku.

        Użycie:
            with telemetry.span("voice.synthesis") as attrs:
                ...; attrs["outcome"] = "error"
        Atrybuty i tak przechodzą przez białą listę przy zapisie.
        """
        started = time.monotonic()
        attrs = {"outcome": outcome, **attributes}
        try:
            yield attrs
        except Exception:
            attrs["outcome"] = "error"
            raise
        finally:
            if self.active and event in KNOWN_EVENTS:
                duration_ms = round(
                    (time.monotonic() - started) * 1000, 3)
                self._emit(event, sanitize_attributes(attrs),
                           duration_ms=duration_ms)

    def _emit(self, event: str, attrs: dict,
              duration_ms: float | None) -> None:
        record = {"name": event, "attributes": dict(attrs),
                  "duration_ms": duration_ms}
        if self._sink is not None:
            self._sink(record)
        if self._tracer is not None:
            span_attrs = dict(attrs)
            if duration_ms is not None:
                span_attrs["duration_ms"] = duration_ms
            with self._tracer.start_as_current_span(
                    event, attributes=span_attrs):
                pass
        if self._counter is not None:
            self._counter.add(1, {"event": event,
                                  "outcome": attrs.get("outcome", "ok")})

    def shutdown(self) -> None:
        for provider in self._providers:
            try:
                provider.shutdown()
            except Exception:
                pass
        self._providers = []


# ---------------------------------------------------------------------------
# Globalna instancja: domyślnie wyłączona, konfiguruje ją main()
# ---------------------------------------------------------------------------

_global = Telemetry()
_global_lock = threading.Lock()


def get_telemetry() -> Telemetry:
    return _global


def set_telemetry(telemetry: Telemetry) -> Telemetry:
    global _global
    with _global_lock:
        _global = telemetry
    return telemetry


def configure_telemetry(*, enabled: bool | None = None,
                        exporter: str | None = None,
                        endpoint: str | None = None,
                        environ: dict | None = None,
                        sink=None, span_exporter=None,
                        sender_consent=None) -> Telemetry:
    """Buduje i ustawia globalną telemetrię z flag i środowiska.

    enabled=None oznacza decyzję ze zmiennej COMMUNICATOR_TELEMETRY
    (domyślnie wyłączone). Endpoint OTLP tylko od użytkownika:
    parametr, COMMUNICATOR_TELEMETRY_ENDPOINT albo standardowa
    OTEL_EXPORTER_OTLP_ENDPOINT; sam endpoint bez włączenia
    niczego nie wysyła.
    """
    env = os.environ if environ is None else environ
    if enabled is None:
        enabled = _env_flag(env.get(ENV_ENABLED))
    if exporter is None:
        exporter = env.get(ENV_EXPORTER) or None
    if endpoint is None:
        endpoint = (env.get(ENV_ENDPOINT)
                    or env.get(ENV_OTEL_ENDPOINT) or None)
    if endpoint and exporter is None:
        exporter = EXPORTER_OTLP
    if sender_consent is not None and enabled \
            and not sender_consent.explicitly_disabled:
        # Świadome włączenie telemetrii włącza jej kategorię
        # w bramce nadawcy; zgoda wylacz dalej ją zatrzymuje.
        from sender_consent import CATEGORY_TELEMETRY
        sender_consent.enable_category(CATEGORY_TELEMETRY)
    telemetry = Telemetry(enabled=enabled, exporter=exporter,
                          endpoint=endpoint, sink=sink,
                          span_exporter=span_exporter,
                          sender_consent=sender_consent)
    return set_telemetry(telemetry)
