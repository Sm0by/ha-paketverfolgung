"""Sendung auf der Kommandozeile abfragen, ohne Home Assistant (nur aiohttp nötig).

python tools/abfrage.py 12345678901 [PLZ]
"""

import asyncio
import pathlib
import sys
import types

import aiohttp

ROOT = pathlib.Path(__file__).parent.parent / "custom_components" / "paketverfolgung"
package = types.ModuleType("paketverfolgung")
package.__path__ = [str(ROOT)]
sys.modules["paketverfolgung"] = package

from paketverfolgung import carriers  # noqa: E402


async def main(raw: str, postcode: str | None = None) -> None:
    """Abfragen und ausgeben."""
    number = carriers.normalize_number(raw)
    ask = carriers.candidates(number) or list(carriers.FETCHERS)
    print("Frage:", ", ".join(carriers.CARRIER_NAMES[c] for c in ask))
    headers = {"User-Agent": "HomeAssistant/paketverfolgung"}
    async with aiohttp.ClientSession(headers=headers) as session:
        try:
            result = await carriers.track(session, number, postcode, ask)
        except carriers.ParcelNotFound:
            print("Nicht gefunden")
            return
        except carriers.CarrierError as err:
            print("Fehler:", err)
            return
    print(f"{carriers.CARRIER_NAMES[result.carrier]}: {result.status} – {result.text}")
    print("Zustellung:", result.expected_from, "bis", result.expected_to)
    print("Zugestellt:", result.delivered_at)
    for event in result.events:
        print(" ", event.time, event.text)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main(*sys.argv[1:]))
