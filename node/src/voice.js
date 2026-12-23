// Profil głosu nadawcy i interfejs syntezatora TTS.
// Odpowiednik voice_clone.py na poziomie interfejsu i rust/src/voice.rs:
// synteza lokalnie u nadawcy jego własnym, sklonowanym głosem; próbka
// głosu nigdy nie leci do odbiorcy. Prawdziwa integracja z Fish Audio
// ani Piper NIE jest przeportowana (patrz README.md) — syntezator to
// interfejs, a FakeSynthesizer jest tylko atrapą do testów/demo.

/** Ustalony, sklonowany profil głosu użytkownika (immutable default). */
export class SenderVoiceProfile {
  constructor(userId, displayName) {
    this.userId = String(userId).toLowerCase();
    this.displayName = displayName ? String(displayName) : this.userId;
  }

  get label() {
    return `${this.userId}.voice`;
  }
}

/**
 * Interfejs syntezatora mowy głosem nadawcy:
 *   available: boolean
 *   mode?: string — tryb zgłaszany przy dostarczeniu
 *     (np. 'cloned_voice' dla prawdziwego klonu)
 *   synthesizePcm16(text, profile) -> Buffer | null
 * Zwraca null, gdy synteza jest niedostępna (brak profilu, brak
 * klucza, błąd) — wtedy działa fallback tekst/TTS systemowy.
 */

/** Brak syntezatora: zawsze fallback na tekst/TTS systemowy. */
export class NoSynthesizer {
  get available() {
    return false;
  }

  synthesizePcm16() {
    return null;
  }
}

/**
 * Atrapa syntezatora do testów i demo: zwraca ciszę PCM16 o długości
 * zależnej od tekstu i zapisuje wywołania. To NIE jest sklonowany
 * głos ani prawdziwe TTS — mode mówi o tym wprost.
 */
export class FakeSynthesizer {
  constructor() {
    this.calls = [];
    this.mode = 'placeholder_voice';
  }

  get available() {
    return true;
  }

  synthesizePcm16(text, profile) {
    this.calls.push({ text, profile: profile?.label ?? null });
    // 20 ms ciszy PCM16 na znak, maks. jedna sekunda — tylko kształt ramki.
    const bytes = Math.min(32000, Math.max(640, text.length * 640));
    return Buffer.alloc(bytes);
  }
}
