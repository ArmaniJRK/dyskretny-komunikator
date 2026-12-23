// Kanały dostarczenia głosu po stronie odbiorcy: słuchawki/głośnik
// albo V2K. Odpowiednik voice_delivery.py i rust/src/voice_delivery.rs.
//
// Uczciwie: kod nie zawiera prawdziwego nadajnika V2K. Kanał `v2k`
// to interfejs pod przyszły zewnętrzny backend; bez niego router
// wraca na słuchawki (fallback). Odbiorca może kanał wyłączyć
// w każdej chwili — wyłączony kanał blokuje dostarczenie BEZ
// cichego fallbacku: wyciszenie to cisza.

export const CHANNEL_HEADPHONES = 'headphones';
export const CHANNEL_V2K = 'v2k';

export function normalizeChannelName(name) {
  switch (String(name ?? '').trim().toLowerCase()) {
    case 'headphones':
    case 'sluchawki':
    case 'słuchawki':
    case 'glosnik':
    case 'głośnik':
    case 'speaker':
      return CHANNEL_HEADPHONES;
    case 'v2k':
      return CHANNEL_V2K;
    default:
      throw new Error(
        `Nieznany kanał głosu: ${JSON.stringify(name)} `
        + '(dostępne: sluchawki, v2k).',
      );
  }
}

function blocked(channel, reason) {
  return { status: 'blocked', channel, reason };
}

// Wspólna bramka reguł: przełącznik odbiorcy, znajomy, akceptacja.
function gate(channel, enabled, senderId, canConnect, audioAllowed) {
  if (!enabled) {
    return blocked(channel, 'kanał wyłączony/wyciszony przez odbiorcę');
  }
  if (!canConnect) {
    return blocked(
      channel,
      `${senderId} nie jest aktywnym znajomym z książki adresowej`,
    );
  }
  if (!audioAllowed) {
    return blocked(channel, 'brak akceptacji połączenia przez odbiorcę');
  }
  return null;
}

class BaseChannel {
  constructor() {
    this.enabled = true;
    this.framesDelivered = 0;
  }

  get available() {
    return true;
  }

  /** Przełącznik odbiorcy: wyłączenie/wyciszenie w każdej chwili. */
  setEnabled(enabled) {
    this.enabled = Boolean(enabled);
  }

  /**
   * Dostarcza ramkę PCM16, jeśli bramka reguł przepuści.
   * Zwraca { status: 'delivered'|'blocked', channel, reason }.
   * Niedostępny backend zgłasza Error (router robi fallback).
   */
  deliverPcm(pcm, { senderId, canConnect, audioAllowed } = {}) {
    const refusal = gate(
      this.name, this.enabled, senderId, canConnect, audioAllowed,
    );
    if (refusal) return refusal;
    this.deliver(pcm);
    this.framesDelivered += 1;
    return { status: 'delivered', channel: this.name, reason: null };
  }
}

/** Słuchawki/głośnik: działający kanał odtwarzania audio (sink). */
export class HeadphoneChannel extends BaseChannel {
  constructor(sink = null) {
    super();
    this.name = CHANNEL_HEADPHONES;
    this.sink = sink;
  }

  deliver(pcm) {
    if (this.sink) this.sink(pcm);
  }
}

/**
 * Interfejs kanału V2K / podobnie działającego systemu.
 * Bez podłączonego backendu kanał jest niedostępny i router
 * wraca na słuchawki. Backend to funkcja (pcm) => void, która
 * może zgłosić Error, gdy dostarczenie się nie powiedzie.
 */
export class V2KChannel extends BaseChannel {
  constructor(backend = null) {
    super();
    this.name = CHANNEL_V2K;
    this.backend = backend;
  }

  get available() {
    return this.backend !== null;
  }

  deliver(pcm) {
    if (!this.backend) {
      throw new Error(
        'brak podłączonego backendu V2K (prototyp nie zawiera nadajnika V2K)',
      );
    }
    this.backend(pcm);
  }
}

/**
 * Wybór kanału odbiorcy z fallbackiem na słuchawki, gdy wybrany
 * kanał jest niedostępny (brak backendu V2K). Wyłączony kanał
 * blokuje bez fallbacku — wyciszenie to cisza.
 */
export class VoiceDeliveryRouter {
  constructor({
    headphones = new HeadphoneChannel(),
    v2k = new V2KChannel(),
    preferred = CHANNEL_HEADPHONES,
  } = {}) {
    this.headphones = headphones;
    this.v2k = v2k;
    this.preferred = normalizeChannelName(preferred);
  }

  select(name) {
    this.preferred = normalizeChannelName(name);
    return this.preferred;
  }

  setEnabled(name, enabled) {
    this.channel(name).setEnabled(enabled);
  }

  channel(name) {
    return normalizeChannelName(name) === CHANNEL_V2K
      ? this.v2k
      : this.headphones;
  }

  get preferredEnabled() {
    return this.channel(this.preferred).enabled;
  }

  get preferredAvailable() {
    return this.channel(this.preferred).available;
  }

  deliverPcm(pcm, options = {}) {
    try {
      return this.channel(this.preferred).deliverPcm(pcm, options);
    } catch (error) {
      if (this.preferred === CHANNEL_HEADPHONES) {
        return blocked(CHANNEL_HEADPHONES, error.message);
      }
      let fallback;
      try {
        fallback = this.headphones.deliverPcm(pcm, options);
      } catch (fallbackError) {
        return blocked(CHANNEL_HEADPHONES, fallbackError.message);
      }
      if (fallback.status !== 'delivered') return fallback;
      return {
        status: 'fallback',
        channel: CHANNEL_HEADPHONES,
        reason: `kanał ${this.preferred} niedostępny (${error.message}); `
          + 'użyto słuchawek/głośnika',
      };
    }
  }
}
