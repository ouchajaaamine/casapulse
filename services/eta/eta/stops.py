"""Public facts about the stops, as the operator or the press publish them. Known in advance, so no leakage.

- ridership 2022: Casatramway 10-year press kit
- correspondences: Le Matin, 19 September 2024 (Anoual and Ibn Tachfine pair with Abdelmoumen and Mdakra)
- railway stations served by the tram: Casatramway press kit
"""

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


def rows():
    """(name, is_correspondence, is_railway, riders in millions) for every stop we know something about."""
    names = CORRESPONDENCES | RAILWAY_STATIONS | set(RIDERSHIP_2022)
    return [(n, n in CORRESPONDENCES, n in RAILWAY_STATIONS, RIDERSHIP_2022.get(n, 0) / 1e6) for n in sorted(names)]
