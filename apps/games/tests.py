from datetime import date
from django.test import TestCase
from django.urls import reverse

from .models import Game, Genre, Platform

class GameDetailViewTest(TestCase):
    def setUp(self):
        self.game = Game.objects.create(
            title="The Witcher 3: Wild Hunt",
            slug="the-witcher-3",
            description="Przykładowy opis gry RPG.",
            developer="CD Projekt RED",
            publisher="CD Projekt"
        )

        self.url = reverse(
            "games:detail",
            kwargs={"slug": self.game.slug}
        )

    def test_game_detail_exists(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "games/detail.html")
        self.assertEqual(response.context['game'], self.game)
        self.assertContains(response, "The Witcher 3: Wild Hunt")

    def test_game_detail_not_found(self):
        non_existing_game_url = reverse("games:detail", kwargs={"slug": "game-doesnt-exists"})
        response = self.client.get(non_existing_game_url)
        self.assertEqual(response.status_code, 404)

class GameListViewTest(TestCase):
    def setUp(self):
        # Genres
        self.rpg = Genre.objects.create(name="RPG", slug="rpg")
        self.action = Genre.objects.create(name="Action", slug="action")
        self.adventure = Genre.objects.create(name="Adventure", slug="adventure")
        self.simulation = Genre.objects.create(name="Simulation", slug="simulation")

        # Platforms
        self.pc = Platform.objects.create(name="PC", slug="pc")
        self.playstation = Platform.objects.create(name="PlayStation", slug="playstation")
        self.switch = Platform.objects.create(name="Switch", slug="switch")

        # Games
        self.witcher = Game.objects.create(
            title="The Witcher 3: Wild Hunt",
            slug="the-witcher-3",
            release_date=date(2015, 5, 19),
            developer="CD Projekt RED",
            publisher="CD Projekt"
        )
        self.witcher.genres.add(self.rpg, self.adventure)
        self.witcher.platforms.add(self.pc, self.playstation)

        self.cyberpunk = Game.objects.create(
            title="Cyberpunk 2077",
            slug="cyberpunk-2077",
            release_date=date(2020, 12, 10),
            developer="CD Projekt RED",
            publisher="CD Projekt"
        )
        self.cyberpunk.genres.add(self.rpg, self.action)
        self.cyberpunk.platforms.add(self.pc, self.playstation)

        self.elden_ring = Game.objects.create(
            title="Elden Ring",
            slug="elden-ring",
            release_date=date(2022, 2, 25),
            developer="FromSoftware",
            publisher="Bandai Namco"
        )
        self.elden_ring.genres.add(self.rpg, self.action)
        self.elden_ring.platforms.add(self.pc, self.playstation)

        self.animal_crossing = Game.objects.create(
            title="Animal Crossing: New Horizons",
            slug="animal-crossing",
            release_date=date(2020, 3, 20),
            developer="Nintendo",
            publisher="Nintendo"
        )
        self.animal_crossing.genres.add(self.simulation)
        self.animal_crossing.platforms.add(self.switch)

        self.demo = Game.objects.create(
            title="SpawnPoint Demo Game",
            slug="spawnpoint-demo",
            release_date=None,
            developer="SpawnPoint Studio",
            publisher="SpawnPoint Studio"
        )
        self.demo.genres.add(self.adventure)
        self.demo.platforms.add(self.pc)

        self.url = reverse("games:list")

    def test_game_list_exists(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "games/list.html")
        self.assertContains(response, "List of games available in the system.")
        
    def test_game_list_contains_all_games(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "games/list.html")

        self.assertCountEqual(
            response.context["games"],
            [
                self.witcher,
                self.cyberpunk,
                self.elden_ring,
                self.animal_crossing,
                self.demo
            ]
        )

    def test_game_search_by_title(self):
        response = self.client.get(self.url, {"q": "witcher"})
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "games/list.html")

        self.assertQuerySetEqual(
            response.context["games"],
            [self.witcher]
        )