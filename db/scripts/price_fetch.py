"""Download each trading day's price change of every listed stock and of the two market indices from the Korea Exchange.

    .venv/bin/python -B db/scripts/price_fetch.py 2018-12-01 2023-12-29

One file per day under .scratch/prices, never committed: the exchange's terms do not allow passing its values on.
A day already downloaded is skipped, so a run that stops can be started again.
"""

import argparse
import http.client
import json
import ssl
import time
from datetime import date, timedelta
from math import isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / ".scratch/prices"
HOST = "data-dbg.krx.co.kr"
STOCKS = ("sto/stk_bydd_trd", "sto/ksq_bydd_trd")
INDICES = {"idx/kospi_dd_trd": "코스피", "idx/kosdaq_dd_trd": "코스닥"}
MARKET_OF = {"코스피": "KOSPI", "코스닥": "KOSDAQ"}


def validate_day(record: dict) -> None:
    indices, stocks = record["index"], record["stocks"]
    if set(indices) != set(MARKET_OF.values()) or not all(map(isfinite, indices.values())):
        raise ValueError("incomplete market indices")
    if {row[2] for row in stocks.values()} != set(indices):
        raise ValueError("incomplete stock markets")
    for code, (change, volume, _) in stocks.items():
        if not code or not isfinite(change) or type(volume) is not int or volume < 0:
            raise ValueError("invalid stock observation")


def day_record(stocks: list[dict], indices: list[dict]) -> dict | None:
    """What the study needs of one day: each index's change and each stock's change, volume and market. None on a closed day."""
    index = {MARKET_OF[row["IDX_NM"]]: float(row["FLUC_RT"]) for row in indices
             if row.get("IDX_NM") in MARKET_OF and row.get("FLUC_RT") not in ("", None)}
    if not index and not stocks and not any(row.get("FLUC_RT") not in ("", None) for row in indices):
        return None
    records = {}
    for row in stocks:
        code = row["ISU_CD"]
        change, volume = float(row["FLUC_RT"]), int(row["ACC_TRDVOL"])
        if code in records:
            raise ValueError("duplicate stock observation")
        records[code] = [change, volume, row["MKT_NM"]]
    record = {"index": index, "stocks": records}
    validate_day(record)
    return record


def ask(key: str, service: str, day: date, attempts: int = 4) -> list[dict]:
    for attempt in range(attempts):
        connection = http.client.HTTPSConnection(HOST, timeout=30, context=ssl.create_default_context())
        try:
            connection.request("GET", f"/svc/apis/{service}?basDd={day:%Y%m%d}", headers={"AUTH_KEY": key, "User-Agent": "Mozilla/5.0 (research client)"})
            response = connection.getresponse()
            body = response.read(64 * 1024 * 1024)
            if response.status != 200:  # a refusal is not a closed day
                raise SystemExit(f"the exchange answered {response.status} for {service} on {day}")
            payload = json.loads(body)
            rows = payload.get("OutBlock_1") if isinstance(payload, dict) else None
            if not isinstance(rows, list) or any(not isinstance(row, dict) or row.get("BAS_DD") != f"{day:%Y%m%d}" for row in rows):
                raise ValueError(f"invalid exchange response for {service} on {day}")
            return rows
        except (OSError, http.client.HTTPException):
            if attempt == attempts - 1:
                raise
            time.sleep(3 * (attempt + 1))
        finally:
            connection.close()
    raise AssertionError("unreachable")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("first_day", type=date.fromisoformat)
    parser.add_argument("last_day", type=date.fromisoformat)
    args = parser.parse_args()
    key = (Path.home() / ".config/riskgraph/krx.key").read_text(encoding="ascii").strip()
    TARGET.mkdir(parents=True, exist_ok=True)
    day, saved, closed = args.first_day, 0, 0
    while day <= args.last_day:
        target = TARGET / f"{day}.json"
        if day.weekday() < 5 and not target.is_file():
            indices = [row for service in INDICES for row in ask(key, service, day)]
            stocks = [row for service in STOCKS for row in ask(key, service, day)]
            record = day_record(stocks, indices)
            target.write_text(json.dumps(record, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            saved, closed = saved + (record is not None), closed + (record is None)
            time.sleep(0.1)
        day += timedelta(days=1)
    print(json.dumps({"trading_days_saved": saved, "closed_days": closed, "through": str(args.last_day)}))


if __name__ == "__main__":
    main()
