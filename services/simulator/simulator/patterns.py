"""What makes a trip slower or faster than distance / speed: time of day and busy stops.

Sources for the data (not for the size of the effects, which are our own assumptions):
- local time: Morocco is back on GMT since 20 September 2026 (decree 2.26.530), so local time = UTC
- busiest stations: Casatramway 10-year press kit, ridership 2022
- correspondences: Le Matin, 19 September 2024 (13 hubs); Anoual and Ibn Tachfine are the other side of
  Abdelmoumen and Mdakra in the press kit
- peak hours 7-9 and 17-19: Casatramway winter timetable as reported by the press
"""

# weekday peaks, local time = UTC
PEAKS = ((7.0, 9.0), (17.0, 19.0))
NIGHT = (21.0, 6.0)

# assumptions: how much slower the vehicles run
PEAK_SPEED = {"tram": 0.80, "bus": 0.70}   # buses cross more junctions
WEEKEND_PEAK_SPEED = {"tram": 0.92, "bus": 0.88}
NIGHT_SPEED = 1.10
PEAK_DWELL = 1.4

# passengers per year, Casatramway 2022
RIDERSHIP_2022 = {
    "Anoual": 2_803_050,
    "Abdelmoumen": 2_676_269,
    "Mdakra": 2_594_541,
    "Ibn Tachfine": 2_500_186,
    "Place des Nations Unies": 2_342_982,
    "Ain Diab Plage": 948_971,
}

CORRESPONDENCES = {
    "Abdellah Ben Cherif", "Al Laymoun", "Place Mohammed V", "Abdelmoumen", "Anoual", "Mohamed Smiha",
    "Place de la Victoire", "Derb Sultan", "Mohammed VI", "Mdakra", "Ibn Tachfine", "Derb Milan",
    "Ali Yata علي يعتة", "Moulay Rachid", "Driss El Harti",
}

RAILWAY_STATIONS = {"Casa Voyageurs", "Casa Port", "Gare Oasis", "Gare Casa Sud"}

# random holds between stops (traffic lights, junctions): chance per segment
HOLD_CHANCE = {"tram": 0.06, "bus": 0.12}
HOLD_CHANCE_PEAK = {"tram": 0.12, "bus": 0.30}
HOLD_S = (20, 90)


def hour_of(now):
    return now.hour + now.minute / 60 + now.second / 3600


def is_weekend(now):
    return now.weekday() >= 5


def in_peak(now):
    h = hour_of(now)
    return any(a <= h < b for a, b in PEAKS)


def in_night(now):
    h = hour_of(now)
    return h >= NIGHT[0] or h < NIGHT[1]


def speed_factor(mode, now):
    if now is None:
        return 1.0
    if in_peak(now):
        return (WEEKEND_PEAK_SPEED if is_weekend(now) else PEAK_SPEED)[mode]
    if in_night(now):
        return NIGHT_SPEED
    return 1.0


def stop_extra_s(name):
    """Extra dwell at a busy stop, before the peak multiplier."""
    extra = 0.0
    if name in CORRESPONDENCES:
        extra += 15
    if name in RAILWAY_STATIONS:
        extra += 12
    if name in RIDERSHIP_2022:
        extra += 8 * RIDERSHIP_2022[name] / 1_000_000   # Anoual about +22 s, Ain Diab Plage about +8 s
    return extra


def dwell_s(name, now, base):
    weekday_peak = now is not None and in_peak(now) and not is_weekend(now)
    return (base + stop_extra_s(name)) * (PEAK_DWELL if weekday_peak else 1.0)


def hold_chance(mode, now):
    if now is not None and in_peak(now) and not is_weekend(now):
        return HOLD_CHANCE_PEAK[mode]
    return HOLD_CHANCE[mode]
