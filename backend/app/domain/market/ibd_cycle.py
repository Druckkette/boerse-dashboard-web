"""Chronological, per-index market cycle under the user-approved v7 rules.

The early FTD status, strict trend quality and Webster-inspired Powertrend are
independent outputs. None of these rules claims to reproduce editorial IBD calls.
"""
from __future__ import annotations

from math import isfinite

import pandas as pd


def _finite(value) -> bool:
    return value is not None and isinstance(value, (int, float)) and isfinite(value)


def _above(row, price, average) -> bool:
    return _finite(row.get(price)) and _finite(row.get(average)) and row[price] > row[average]


def strict_trend_quality(row) -> bool:
    return bool(
        row.get("OHLC_Complete", True)
        and _above(row, "Close", "EMA21") and _above(row, "Close", "SMA200")
        and row.get("Consec_Low_above_21", 0) >= 3
        and row.get("Consec_Low_above_50", 0) >= 3
        and row.get("MA_Order_Streak", 0) >= 3
        and row.get("EMA21_Rising", False) and row.get("SMA50_Rising", False)
        and row.get("Market_Structure") == "up"
    )


def _advance_distribution(events, index, row, *, add=True):
    # An expired/recovered event is removed permanently, including after pullbacks.
    events[:] = [
        (day, reference) for day, reference in events
        if index - day < 25
        and not (index > day and _finite(row.get("High")) and row["High"] >= reference * 1.05)
    ]
    if add and row.get("Is_Distribution", False):
        events.append((index, row["Close"]))


def compute_ibd_cycle(frame: pd.DataFrame) -> pd.DataFrame:
    df = frame.copy()
    rows = df.to_dict("records")
    dates = [pd.Timestamp(day).strftime("%Y-%m-%d") for day in df.index]
    state = "neutral"
    anchor = None
    floor = None
    ftd = None
    ftd_low = None
    first_ftd = None
    phase_high = None
    established = None
    structure_low = None
    negated = False
    held_21 = False
    below_21 = 0
    recovery_closes = 0
    active_distribution = []
    reason = None
    reason_code = None
    quality_since = None
    power_active = False
    power_state = "off"
    power_start = None
    power_pressure = None
    power_reason = None
    output = []

    def reset_cycle():
        nonlocal anchor, floor, ftd, ftd_low, first_ftd, phase_high, established
        nonlocal structure_low, negated, held_21, below_21, recovery_closes
        anchor = floor = ftd = ftd_low = first_ftd = phase_high = established = structure_low = None
        negated = held_21 = False
        below_21 = recovery_closes = 0
        active_distribution.clear()

    for index, row in enumerate(rows):
        previous = rows[index - 1] if index else row
        complete = bool(row.get("OHLC_Complete", True))
        transition = None
        transition_code = None
        quality = strict_trend_quality(row)
        quality_since = (quality_since or dates[index]) if quality else None
        above_21 = _above(row, "Close", "EMA21")
        higher_volume = bool(
            index and _finite(row.get("Volume")) and _finite(previous.get("Volume"))
            and row["Volume"] > previous["Volume"] > 0
        )
        if not complete:
            below_21 = recovery_closes = 0
        if complete and first_ftd is not None:
            _advance_distribution(active_distribution, index, row)
            phase_high = max(phase_high, row["High"])
        hard_red = None
        if complete and first_ftd is not None:
            if row["Low"] < floor:
                hard_red = ("Bodenmarke unterschritten; Rallyversuch beendet", "rally_low_break")
            elif row["Close"] <= phase_high * .90:
                hard_red = ("Dashboard-Risikoregel: mindestens 10% Rückgang vom Hoch der aktiven Phase", "phase_drawdown_10pct")
            else:
                high_confirmed = row.get("Latest_Swing_High_Confirmed_At")
                low_confirmed = row.get("Latest_Swing_Low_Confirmed_At")
                fresh_down = bool(
                    row.get("Market_Structure") == "down"
                    and isinstance(high_confirmed, str) and isinstance(low_confirmed, str)
                    and high_confirmed > dates[first_ftd] and low_confirmed > dates[first_ftd]
                    and (high_confirmed == dates[index] or low_confirmed == dates[index])
                )
                if fresh_down:
                    hard_red = ("Neue bestätigte tiefere Swing-Hochs und -Tiefs seit dem Startschuss", "new_down_structure")
                elif established is not None:
                    if _finite(row.get("SMA200")) and row["Close"] < row["SMA200"]:
                        hard_red = ("Etablierter Trend: Schlusskurs unter 200-SMA", "established_sma200_break")
                    elif _finite(row.get("SMA50")) and row["Close"] < row["SMA50"] and len(active_distribution) >= 4:
                        hard_red = ("Etablierter Trend: unter 50-SMA bei mindestens vier Distributionstagen des Zyklus", "established_sma50_distribution")

        if index and complete:
            if hard_red:
                state = "rot"
                transition, transition_code = hard_red
                reset_cycle()
            elif state == "neutral":
                highs = [r["High"] for r in rows[max(0, index - 59):index + 1] if _finite(r.get("High"))]
                peak = max(highs, default=0)
                drawdown = (row["Close"] / peak - 1) * 100 if peak > 0 else 0
                below_50 = _finite(row.get("SMA50")) and row["Close"] < row["SMA50"]
                if drawdown <= -8 or (below_50 and (drawdown <= -3 or row["Dist_Count_25"] >= 3)):
                    state = "rot"
                    transition = "Dashboard-Näherung: Korrektur erkannt; Rallyversuch wird beobachtet"
                    transition_code = "correction_approximation"
                    reset_cycle()
            elif state == "rot":
                if anchor is not None and index > anchor and row["Low"] < floor:
                    reset_cycle()
                if anchor is None and (row["Pct_Change"] > 0 or row.get("True_Closing_Range", row["Closing_Range"]) >= .5):
                    anchor, floor = index, row["Low"]

            if not hard_red and anchor is not None and state != "neutral":
                valid_ftd = bool(index >= anchor + 3 and row["Pct_Change"] >= 1 and higher_volume and row["Low"] >= floor)
                # Only the first FTD resets the distribution cycle and risk high.
                if valid_ftd and (state == "rot" or negated):
                    if first_ftd is None:
                        first_ftd = index
                        phase_high = row["High"]
                        active_distribution.clear()
                    ftd, ftd_low, negated = index, row["Low"], False
                    held_21, below_21, recovery_closes = above_21, 0, 0
                    state = "gruen"
                    transition = "Gültiger Startschuss bestätigt den frühen Aufwärtstrend"
                    transition_code = "ftd_confirmed"
                elif first_ftd is not None:
                    if not negated and row["Close"] < ftd_low:
                        negated = True
                        state = "gelb_trend_unter_druck" if established is not None else "gelb_rally_unter_druck"
                        recovery_closes = 0
                        transition = "Startschuss/FTD per Schlusskurs negiert; Bodenmarke hält"
                        transition_code = "ftd_negated"
                    elif state == "gelb_trend_unter_druck" and (not negated or established is not None):
                        recovery_closes = recovery_closes + 1 if above_21 else 0
                        if recovery_closes >= 2 and _finite(row.get("ATR21")) and row["Close"] >= row["EMA21"] + .1 * row["ATR21"]:
                            state = "gruen"
                            below_21 = 0
                            transition = "21-EMA qualifiziert zurückerobert; früher Aufwärtstrend erholt"
                            transition_code = "pressure_recovered"
                    elif state == "gruen":
                        # Persistent weak averages at the FTD are warnings. A new
                        # break requires a recovery since the FTD or a fresh cross.
                        below_21 = below_21 + 1 if held_21 and not above_21 else 0
                        negative_cross = bool(
                            all(_finite(r.get(k)) for r in (previous, row) for k in ("EMA21", "SMA50"))
                            and previous["EMA21"] >= previous["SMA50"] and row["EMA21"] < row["SMA50"]
                        )
                        new_50_break = bool(
                            _above(previous, "Close", "SMA50") and _finite(row.get("SMA50"))
                            and _finite(row.get("ATR21")) and row["Close"] < row["SMA50"] - .5 * row["ATR21"]
                            and (higher_volume or (_finite(row.get("Vol_SMA50")) and _finite(row.get("Volume")) and row["Volume"] > row["Vol_SMA50"]))
                        )
                        if below_21 >= 3:
                            transition, transition_code = "Drei neue Schlusskurse unter der zuvor zurückeroberten 21-EMA", "ema21_pressure"
                        elif new_50_break:
                            transition, transition_code = "Neuer deutlicher volumenbestätigter Bruch der 50-SMA", "sma50_pressure"
                        elif negative_cross:
                            transition, transition_code = "Neue negative Kreuzung: 21-EMA unter 50-SMA", "ma_cross_pressure"
                        elif established is not None and structure_low is not None and row["Close"] < structure_low:
                            transition, transition_code = "Schlusskurs unter letztem bestätigten höheren Swing-Tief", "swing_low_pressure"
                        if transition:
                            state, recovery_closes = "gelb_trend_unter_druck", 0
                    held_21 = held_21 or above_21
                if first_ftd is not None and quality:
                    established = established or dates[index]
                    if _finite(row.get("Latest_Swing_Low")):
                        structure_low = row["Latest_Swing_Low"]

        if transition:
            reason, reason_code = transition, transition_code

        # A separate state machine, including its own retained 10/5 pressure rule.
        if complete and index:
            activation = bool(
                row.get("Consec_Low_above_21", 0) >= 10 and row.get("Consec_EMA21_Above_SMA50", 0) >= 5
                and row.get("SMA50_Rising_1D", False)
                and row.get("Positive_Or_Flat_Day", row["Close"] >= previous["Close"])
                and row["Close"] >= previous["Close"]
            )
            if power_active and _finite(row.get("EMA21")) and _finite(row.get("SMA50")) and row["EMA21"] < row["SMA50"] and row["Close"] < previous["Close"]:
                power_active, power_state, power_start, power_pressure = False, "off", None, None
                power_reason = "Powertrend beendet: 21-EMA unter 50-SMA und negativer Tagesabschluss"
            elif not power_active and activation:
                power_active, power_state, power_start = True, "on", dates[index]
                power_reason = "Powertrend aktiviert: 10/5-Regel, steigende 50-SMA und positiver/neutraler Tag"
            elif power_active:
                under_pressure = bool(row.get("Consec_Close_Below_21", 0) >= 3 or (
                    _finite(row.get("SMA50")) and _finite(row.get("ATR21")) and row["Close"] < row["SMA50"] - .5 * row["ATR21"]
                ))
                if power_state == "on" and under_pressure:
                    power_state, power_pressure = "under_pressure", dates[index]
                elif power_state == "under_pressure" and activation:
                    power_state, power_pressure = "on", None
                power_reason = "Dashboard-Zusatz: Powertrend unter Druck; vollständige 10/5-Wiederqualifikation erforderlich" if power_state == "under_pressure" else "Powertrend formal aktiv"

        active_count = len(active_distribution) if first_ftd is not None else None
        output.append({
            "Ampel_Phase": state, "Ampel_Logic": "ibd",
            "Anchor_Date": dates[anchor] if anchor is not None else None, "Floor_Mark": floor,
            "Startschuss_Date": dates[ftd] if ftd is not None else None, "Startschuss_Low": ftd_low,
            "Startschuss_Bonus": _above(rows[ftd], "Close", "EMA21") if ftd is not None else None,
            "Uptrend_High": phase_high, "Established_Since": established,
            "Trend_Quality_Confirmed": quality, "Trend_Quality_Since": quality_since,
            "Rolling_Dist_Count_25": row["Dist_Count_25"], "Active_Dist_Count": active_count,
            "Dist_Count_25": active_count if active_count is not None else row["Dist_Count_25"],
            "Distribution_Cycle_Start_Date": dates[first_ftd] if first_ftd is not None else None,
            "Green_Below_SMA200": state == "gruen" and not _above(row, "Close", "SMA200"),
            "Phase_Reason": reason, "Phase_Reason_Code": reason_code,
            "FTD_Negated": negated,
            "FTD_Intraday_Undercut": bool(complete and ftd is not None and row["Low"] < ftd_low),
            "PowerTrend_State": power_state, "PowerTrend_Start_Date": power_start,
            "PowerTrend_Pressure_Since": power_pressure, "PowerTrend_Formally_Active": power_active,
            "PowerTrend_Reason": power_reason,
        })
    for column in output[0] if output else []:
        df[column] = [result[column] for result in output]
    return df
