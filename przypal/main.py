#!/usr/bin/env python3
"""
Przypał — symulacja powiadomienia o zbliżaniu się.

Armani siedzi w domu. Michał (blocked) mieszka 300 m na wschód.
Dystans powiadomienia: 250 m. Michał idzie w stronę domu Armaniego;
przy 250 m pojawia się alert: szczekanie psów z kierunku wschodniego
(z prawej strony, gdy Armani jest zwrócony na północ).
"""

from pathlib import Path

from przypal import (Location, ProximityMonitor, TrackedUser,
                     distance_m, synthesize_barking_dogs_wav)


def main() -> None:
    home = Location(52.2297, 21.0122)  # przykładowy dom Armaniego
    monitor = ProximityMonitor(receiver_location=home, heading_deg=0.0)
    monitor.add_user(TrackedUser(
        id="michal", display_name="Michał", relation="blocked",
        dog_flag=True, alert_distance_m=250, alert_sound="barking_dogs",
        location_sharing_consent=True))  # symulacja: położenie udostępnione

    print("Armani w domu. Michał mieszka 300 m na wschód. "
          "Dystans powiadomienia: 250 m.\n")
    # Psy szczekają ciągle od 250 m do 0 m, coraz głośniej.
    for east_m in (300, 250, 200, 150, 100, 50, 0):
        location = home.offset(east_m=east_m)
        alert = monitor.update_location("michal", location)
        dist = distance_m(home, location)
        if alert and alert.audible:
            print(f"  Michał {dist:.0f} m -> PSY: {alert.message}")
        else:
            print(f"  Michał {dist:.0f} m -> cisza")

    print("\nTryb 'nie przeszkadzać': psy go ignorują, jak dzwoneczek.")
    monitor.dnd = True
    alert = monitor.update_location("michal", home.offset(east_m=100))
    print(f"  DND, Michał 100 m -> PSY: {alert.message}")

    print("\nKomenda 'wycisz psy':")
    monitor.mute_dogs()
    alert = monitor.update_location("michal", home.offset(east_m=50))
    print(f"  Michał 50 m -> {alert.message} (słyszalne: {alert.audible})")
    monitor.unmute_dogs()

    alert = monitor.update_location("michal", home.offset(east_m=100))
    wav = synthesize_barking_dogs_wav(
        Path(__file__).with_name("alert_barking_dogs.wav"),
        pan=alert.stereo_pan, volume=alert.volume)
    print(f"\nDźwięk szczekania psów zapisany: {wav.name} "
          f"(panorama stereo {alert.stereo_pan:+.2f}, "
          f"głośność {alert.volume:.0%})")


if __name__ == "__main__":
    main()
