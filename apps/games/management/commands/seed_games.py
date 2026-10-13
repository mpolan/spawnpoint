
from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from apps.games.models import Game, Platform, Genre


class Command(BaseCommand):
    help = "Seed database with sample games, genres and platforms."

    def handle(self, *args, **options):
        self.stdout.write("Seeding games database...")

        with transaction.atomic():
            seed_data()

        self.stdout.write(
            self.style.SUCCESS("Games database seeded successfully.")
        )


def seed_data():
    # ============== GENRES ==============

    genre_names = [
        "RPG",
        "Action",
        "Adventure",
        "Strategy",
        "Simulation",
        "FPS",
    ]

    genres = {}

    for name in genre_names:
        genre, created = Genre.objects.update_or_create(
            slug=slugify(name),
            defaults={"name": name},
        )
        genres[name] = genre

    # ============== PLATFORMS ==============

    platform_names = [
        "PC",
        "PlayStation",
        "Xbox",
        "Switch",
    ]

    platforms = {}

    for name in platform_names:
        platform, created = Platform.objects.update_or_create(
            slug=slugify(name),
            defaults={"name": name},
        )
        platforms[name] = platform

    # ============== GAMES ==============

    games_data = [
        {
            "title": "The Witcher 3: Wild Hunt",
            "description": (
                "Fabularna gra RPG osadzona w otwartym świecie fantasy. "
                "Gracz wciela się w Geralta z Rivii, łowcę potworów, "
                "który poszukuje swojej przybranej córki Ciri."
            ),
            "release_date": date(2015, 5, 19),
            "developer": "CD Projekt RED",
            "publisher": "CD Projekt",
            "genres": ["RPG", "Adventure"],
            "platforms": ["PC", "PlayStation", "Xbox", "Switch"],
        },
        {
            "title": "Cyberpunk 2077",
            "description": (
                "Gra RPG akcji rozgrywająca się w futurystycznym Night City. "
                "Gracz wciela się w V, najemnika próbującego przetrwać "
                "w świecie korporacji, technologii i cyberwszczepów."
            ),
            "release_date": date(2020, 12, 10),
            "developer": "CD Projekt RED",
            "publisher": "CD Projekt",
            "genres": ["RPG", "Action"],
            "platforms": ["PC", "PlayStation", "Xbox", "Switch"],
        },
        {
            "title": "Elden Ring",
            "description": (
                "Gra action RPG w mrocznym świecie fantasy. "
                "Gracz eksploruje Ziemie Pomiędzy, walczy z wymagającymi "
                "przeciwnikami i dąży do zdobycia tytułu Elden Lord."
            ),
            "release_date": date(2022, 2, 25),
            "developer": "FromSoftware",
            "publisher": "Bandai Namco Entertainment",
            "genres": ["RPG", "Action"],
            "platforms": ["PC", "PlayStation", "Xbox"],
        },
        {
            "title": "Baldur's Gate 3",
            "description": (
                "Fabularna gra RPG oparta na zasadach Dungeons & Dragons. "
                "Oferuje turową walkę, rozbudowane dialogi, "
                "towarzyszy oraz decyzje wpływające na przebieg fabuły."
            ),
            "release_date": date(2023, 8, 3),
            "developer": "Larian Studios",
            "publisher": "Larian Studios",
            "genres": ["RPG", "Strategy"],
            "platforms": ["PC", "PlayStation", "Xbox"],
        },
        {
            "title": "Stardew Valley",
            "description": (
                "Symulator życia na farmie. Gracz rozwija gospodarstwo, "
                "uprawia rośliny, hoduje zwierzęta, eksploruje kopalnie "
                "i buduje relacje z mieszkańcami miasteczka."
            ),
            "release_date": date(2016, 2, 26),
            "developer": "ConcernedApe",
            "publisher": "ConcernedApe",
            "genres": ["Simulation", "RPG"],
            "platforms": ["PC", "PlayStation", "Xbox", "Switch"],
        },
        {
            "title": "Hollow Knight",
            "description": (
                "Dwuwymiarowa gra akcji i eksploracji osadzona "
                "w podziemnym królestwie Hallownest. Gracz odkrywa "
                "sekrety świata i walczy z wymagającymi bossami."
            ),
            "release_date": date(2017, 2, 24),
            "developer": "Team Cherry",
            "publisher": "Team Cherry",
            "genres": ["Action", "Adventure"],
            "platforms": ["PC", "PlayStation", "Xbox", "Switch"],
        },
        {
            "title": "Hades",
            "description": (
                "Dynamiczna gra roguelike, w której gracz wciela się "
                "w Zagreusa, syna Hadesa. Każda próba ucieczki "
                "z podziemi pozwala zdobywać nowe umiejętności."
            ),
            "release_date": date(2020, 9, 17),
            "developer": "Supergiant Games",
            "publisher": "Supergiant Games",
            "genres": ["Action", "RPG"],
            "platforms": ["PC", "PlayStation", "Xbox", "Switch"],
        },
        {
            "title": "Sid Meier's Civilization VI",
            "description": (
                "Turowa gra strategiczna polegająca na rozwijaniu "
                "cywilizacji od starożytności do współczesności. "
                "Gracz zarządza miastami, dyplomacją, nauką i wojskiem."
            ),
            "release_date": date(2016, 10, 21),
            "developer": "Firaxis Games",
            "publisher": "2K",
            "genres": ["Strategy", "Simulation"],
            "platforms": ["PC", "PlayStation", "Xbox", "Switch"],
        },
        {
            "title": "DOOM Eternal",
            "description": (
                "Dynamiczna strzelanka pierwszoosobowa, w której "
                "gracz wciela się w Doom Slayera i walczy "
                "z hordami demonów przy użyciu różnorodnej broni."
            ),
            "release_date": date(2020, 3, 20),
            "developer": "id Software",
            "publisher": "Bethesda Softworks",
            "genres": ["FPS", "Action"],
            "platforms": ["PC", "PlayStation", "Xbox", "Switch"],
        },
        {
            "title": "It Takes Two",
            "description": (
                "Kooperacyjna gra przygodowa przeznaczona dla dwóch "
                "graczy. Bohaterowie Cody i May muszą współpracować, "
                "rozwiązując zagadki i pokonując kolejne przeszkody."
            ),
            "release_date": date(2021, 3, 26),
            "developer": "Hazelight Studios",
            "publisher": "Electronic Arts",
            "genres": ["Adventure", "Action"],
            "platforms": ["PC", "PlayStation", "Xbox", "Switch"],
        },
        {
            "title": "Animal Crossing: New Horizons",
            "description": (
                "Symulator życia na wyspie, na której gracz rozwija "
                "własną społeczność, dekoruje otoczenie, zbiera "
                "przedmioty i poznaje nowych mieszkańców."
            ),
            "release_date": date(2020, 3, 20),
            "developer": "Nintendo EPD",
            "publisher": "Nintendo",
            "genres": ["Simulation"],
            "platforms": ["Switch"],
        },
        {
            # Fikcyjna gra do sprawdzania brakujących danych.
            "title": "SpawnPoint Demo Game",
            "description": "",
            "release_date": None,
            "developer": "SpawnPoint Studio",
            "publisher": "SpawnPoint Studio",
            "genres": ["Adventure"],
            "platforms": ["PC"],
        },
    ]

    # ============== INSERT / UPDATE ==============

    for data in games_data:
        game, created = Game.objects.update_or_create(
            slug=slugify(data["title"]),
            defaults={
                "title": data["title"],
                "description": data["description"],
                "release_date": data["release_date"],
                "developer": data["developer"],
                "publisher": data["publisher"],
            },
        )

        game.genres.set(
            [genres[name] for name in data["genres"]]
        )

        game.platforms.set(
            [platforms[name] for name in data["platforms"]]
        )
