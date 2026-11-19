"""Corrections to the XKLS (Bursa Malaysia) exchange calendar.

The XKLS calendar from ``exchange_calendars`` misses some Malaysian holidays
(special public holidays and some moving religious dates). These dates were
checked on 19 November 2026 against Yahoo Finance daily data for five large,
liquid Bursa stocks (Maybank 1155, Public Bank 1295, CIMB 1023, Tenaga 5347
and Axiata 6888). All five agreed exactly on every date below. The 2026
dates are also confirmed by Bursa Malaysia closure announcements reported in
the press (Hari Raya Aidilfitri 20 March; Agong's birthday 2 June).

The calendar is used for freshness checks, missing-session reports, feature
continuity and the next trading date. Dates after 2026 come from the library
alone until Bursa publishes its official trading calendar; review them then.
"""

from datetime import date


# Bursa was closed (no trading in any of the five stocks), but XKLS lists a session.
EXTRA_HOLIDAYS: dict[date, str] = {
    date(2017, 5, 30): "No trading recorded (public holiday not in XKLS)",
    date(2020, 6, 1): "No trading recorded (public holiday not in XKLS)",
    date(2021, 12, 3): "No trading recorded (public holiday not in XKLS)",
    date(2022, 5, 16): "No trading recorded (Wesak Day replacement holiday)",
    date(2022, 11, 18): "No trading recorded (15th General Election special holiday)",
    date(2022, 11, 28): "No trading recorded (special public holiday)",
    date(2023, 2, 6): "No trading recorded (Thaipusam replacement holiday)",
    date(2024, 3, 28): "No trading recorded (Nuzul Al-Quran; XKLS uses 27 March)",
    date(2025, 9, 15): "No trading recorded (special public holiday)",
    date(2026, 3, 20): "Hari Raya Aidilfitri (Bursa announcement)",
    date(2026, 6, 2): "Agong's birthday (Bursa announcement)",
}

# Bursa traded normally (real volume in all five stocks), but XKLS lists a holiday.
EXTRA_SESSIONS: dict[date, str] = {
    date(2024, 3, 27): "Normal trading recorded; XKLS places Nuzul Al-Quran on this date",
}

CHECKED_ON = date(2026, 11, 19)
