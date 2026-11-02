
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Game, Genre, Platform, Review, GameFollow


# =========================================================
# GAME DETAIL TESTS
# =========================================================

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
        non_existing_game_url = reverse(
            "games:detail",
            kwargs={"slug": "game-doesnt-exists"}
        )
        response = self.client.get(non_existing_game_url)
        self.assertEqual(response.status_code, 404)


# =========================================================
# GAME LIST TESTS
# =========================================================

class GameListViewTest(TestCase):
    def setUp(self):
        # Genres
        self.rpg = Genre.objects.create(name="RPG", slug="rpg")
        self.action = Genre.objects.create(name="Action", slug="action")
        self.adventure = Genre.objects.create(
            name="Adventure", slug="adventure"
        )
        self.simulation = Genre.objects.create(
            name="Simulation", slug="simulation"
        )

        # Platforms
        self.pc = Platform.objects.create(name="PC", slug="pc")
        self.playstation = Platform.objects.create(
            name="PlayStation", slug="playstation"
        )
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
        self.assertContains(
            response, "Przeglądaj katalog i znajdź kolejny tytuł do ogrania."
        )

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


# =========================================================
# SHARED TEST DATA
# =========================================================

class GamesInteractionTestBase(TestCase):
    """
    Common setup for review and follow/unfollow tests.
    Each test receives an isolated database.
    """

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="testuser",
            password="TestPassword123!"
        )

        self.other_user = User.objects.create_user(
            username="otheruser",
            password="TestPassword123!"
        )

        self.game = Game.objects.create(
            title="Test Game",
            slug="test-game",
            developer="Test Studio",
            publisher="Test Publisher"
        )

        self.detail_url = reverse(
            "games:detail",
            kwargs={"slug": self.game.slug}
        )

        self.review_url = reverse(
            "games:review",
            kwargs={"slug": self.game.slug}
        )

        self.follow_url = reverse(
            "games:follow",
            kwargs={"slug": self.game.slug}
        )


# =========================================================
# REVIEW CREATE TESTS
# =========================================================

class ReviewCreateViewTest(GamesInteractionTestBase):

    def test_authenticated_user_can_create_review(self):
        self.client.force_login(self.user)

        response = self.client.post(
            self.review_url,
            {
                "rating": 5,
                "body": "Bardzo dobra gra!"
            }
        )

        review = Review.objects.get(game=self.game, user=self.user)
        self.assertRedirects(response, self.detail_url + f"#review-{review.pk}")

        self.assertTrue(
            Review.objects.filter(
                game=self.game,
                user=self.user,
                rating=5,
                body="Bardzo dobra gra!"
            ).exists()
        )

    def test_user_cannot_create_duplicate_review(self):
        Review.objects.create(
            game=self.game,
            user=self.user,
            rating=4,
            body="Pierwsza recenzja"
        )

        self.client.force_login(self.user)

        response = self.client.post(
            self.review_url,
            {
                "rating": 5,
                "body": "Druga recenzja"
            }
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            Review.objects.filter(
                game=self.game,
                user=self.user
            ).count(),
            1
        )

        review = Review.objects.get(
            game=self.game,
            user=self.user
        )

        self.assertEqual(review.rating, 4)
        self.assertEqual(review.body, "Pierwsza recenzja")

    def test_invalid_rating_does_not_create_review(self):
        self.client.force_login(self.user)

        response = self.client.post(
            self.review_url,
            {
                "rating": 8,
                "body": "Niepoprawna ocena"
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Review.objects.filter(
                game=self.game,
                user=self.user
            ).exists()
        )
        self.assertTrue(response.context["form"].errors)

    def test_anonymous_user_cannot_create_review(self):
        response = self.client.post(
            self.review_url,
            {
                "rating": 5,
                "body": "Anonimowa recenzja"
            }
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Review.objects.count(), 0)

    def test_invalid_review_preserves_follow_button_state(self):
        """
        Regression test: an invalid review form should not
        display Follow when the user already follows the game.
        """

        follow = GameFollow.objects.create(
            game=self.game,
            user=self.user
        )

        self.client.force_login(self.user)

        response = self.client.post(
            self.review_url,
            {
                "rating": 8,
                "body": "Niepoprawna ocena"
            }
        )

        unfollow_url = reverse(
            "games:unfollow",
            kwargs={"pk": follow.pk}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, unfollow_url)


# =========================================================
# REVIEW UPDATE TESTS
# =========================================================

class ReviewUpdateViewTest(GamesInteractionTestBase):

    def setUp(self):
        super().setUp()

        self.review = Review.objects.create(
            game=self.game,
            user=self.user,
            rating=3,
            body="Stara recenzja"
        )

        self.update_url = reverse(
            "games:update-review",
            kwargs={"pk": self.review.pk}
        )

    def test_update_form_contains_existing_data(self):
        self.client.force_login(self.user)

        response = self.client.get(self.update_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "games/review_update.html"
        )

        self.assertEqual(
            response.context["form"].instance,
            self.review
        )

        self.assertEqual(
            response.context["form"]["rating"].value(),
            3
        )

    def test_user_can_update_own_review(self):
        self.client.force_login(self.user)

        response = self.client.post(
            self.update_url,
            {
                "rating": 5,
                "body": "Zaktualizowana recenzja"
            }
        )

        self.assertRedirects(response, self.detail_url + f"#review-{self.review.pk}")

        self.review.refresh_from_db()

        self.assertEqual(self.review.rating, 5)
        self.assertEqual(
            self.review.body,
            "Zaktualizowana recenzja"
        )

        self.assertEqual(self.review.user, self.user)
        self.assertEqual(self.review.game, self.game)

    def test_user_cannot_update_other_users_review(self):
        self.client.force_login(self.other_user)

        response = self.client.post(
            self.update_url,
            {
                "rating": 1,
                "body": "Nieautoryzowana zmiana"
            }
        )

        self.assertEqual(response.status_code, 404)

        self.review.refresh_from_db()

        self.assertEqual(self.review.rating, 3)
        self.assertEqual(self.review.body, "Stara recenzja")

    def test_invalid_rating_does_not_update_review(self):
        self.client.force_login(self.user)

        response = self.client.post(
            self.update_url,
            {
                "rating": 10,
                "body": "Niepoprawna aktualizacja"
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

        self.review.refresh_from_db()

        self.assertEqual(self.review.rating, 3)
        self.assertEqual(self.review.body, "Stara recenzja")


# =========================================================
# REVIEW DELETE TESTS
# =========================================================

class ReviewDeleteViewTest(GamesInteractionTestBase):

    def setUp(self):
        super().setUp()

        self.review = Review.objects.create(
            game=self.game,
            user=self.user,
            rating=4,
            body="Recenzja do usunięcia"
        )

        self.delete_url = reverse(
            "games:delete-review",
            kwargs={"pk": self.review.pk}
        )

    def test_get_does_not_delete_review(self):
        self.client.force_login(self.user)

        response = self.client.get(self.delete_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "confirm_delete.html"
        )

        self.assertTrue(
            Review.objects.filter(pk=self.review.pk).exists()
        )

    def test_user_can_delete_own_review(self):
        self.client.force_login(self.user)

        response = self.client.post(self.delete_url)

        self.assertRedirects(response, self.detail_url + "#game-reviews")

        self.assertFalse(
            Review.objects.filter(pk=self.review.pk).exists()
        )

    def test_user_cannot_delete_other_users_review(self):
        self.client.force_login(self.other_user)

        response = self.client.post(self.delete_url)

        self.assertEqual(response.status_code, 404)

        self.assertTrue(
            Review.objects.filter(pk=self.review.pk).exists()
        )

    def test_anonymous_user_cannot_delete_review(self):
        response = self.client.post(self.delete_url)

        self.assertEqual(response.status_code, 302)

        self.assertTrue(
            Review.objects.filter(pk=self.review.pk).exists()
        )


# =========================================================
# GAME FOLLOW / UNFOLLOW TESTS
# =========================================================

class GameFollowViewTest(GamesInteractionTestBase):

    def test_user_can_follow_game(self):
        self.client.force_login(self.user)

        response = self.client.post(self.follow_url)

        self.assertRedirects(response, self.detail_url + "#game-follow")

        self.assertTrue(
            GameFollow.objects.filter(
                game=self.game,
                user=self.user
            ).exists()
        )

    def test_follow_does_not_create_duplicate(self):
        self.client.force_login(self.user)

        self.client.post(self.follow_url)
        response = self.client.post(self.follow_url)

        self.assertRedirects(response, self.detail_url + "#game-follow")

        self.assertEqual(
            GameFollow.objects.filter(
                game=self.game,
                user=self.user
            ).count(),
            1
        )

    def test_user_can_unfollow_game(self):
        follow = GameFollow.objects.create(
            game=self.game,
            user=self.user
        )

        unfollow_url = reverse(
            "games:unfollow",
            kwargs={"pk": follow.pk}
        )

        self.client.force_login(self.user)

        response = self.client.post(unfollow_url)

        self.assertRedirects(response, self.detail_url + "#game-follow")

        self.assertFalse(
            GameFollow.objects.filter(pk=follow.pk).exists()
        )

    def test_user_cannot_unfollow_other_users_game(self):
        follow = GameFollow.objects.create(
            game=self.game,
            user=self.other_user
        )

        unfollow_url = reverse(
            "games:unfollow",
            kwargs={"pk": follow.pk}
        )

        self.client.force_login(self.user)

        response = self.client.post(unfollow_url)

        self.assertEqual(response.status_code, 404)

        self.assertTrue(
            GameFollow.objects.filter(pk=follow.pk).exists()
        )

    def test_anonymous_user_cannot_follow_game(self):
        response = self.client.post(self.follow_url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(GameFollow.objects.count(), 0)

    def test_anonymous_user_cannot_unfollow_game(self):
        follow = GameFollow.objects.create(
            game=self.game,
            user=self.user
        )

        unfollow_url = reverse(
            "games:unfollow",
            kwargs={"pk": follow.pk}
        )

        response = self.client.post(unfollow_url)

        self.assertEqual(response.status_code, 302)

        self.assertTrue(
            GameFollow.objects.filter(pk=follow.pk).exists()
        )

    def test_follow_and_unfollow_only_allow_post(self):
        follow = GameFollow.objects.create(
            game=self.game,
            user=self.user
        )

        unfollow_url = reverse(
            "games:unfollow",
            kwargs={"pk": follow.pk}
        )

        self.client.force_login(self.user)

        follow_response = self.client.get(self.follow_url)
        unfollow_response = self.client.get(unfollow_url)

        self.assertEqual(follow_response.status_code, 405)
        self.assertEqual(unfollow_response.status_code, 405)

        self.assertTrue(
            GameFollow.objects.filter(pk=follow.pk).exists()
        )

    def test_user_can_follow_multiple_games(self):
        second_game = Game.objects.create(
            title="Second Game",
            slug="second-game",
            developer="Second Studio",
            publisher="Second Publisher"
        )

        self.client.force_login(self.user)

        self.client.post(self.follow_url)

        second_follow_url = reverse(
            "games:follow",
            kwargs={"slug": second_game.slug}
        )

        self.client.post(second_follow_url)

        self.assertEqual(
            GameFollow.objects.filter(user=self.user).count(),
            2
        )

        first_detail = self.client.get(self.detail_url)

        second_detail = self.client.get(
            reverse(
                "games:detail",
                kwargs={"slug": second_game.slug}
            )
        )

        self.assertEqual(first_detail.status_code, 200)
        self.assertEqual(second_detail.status_code, 200)

        self.assertEqual(
            first_detail.context["user_follow"].game,
            self.game
        )

        self.assertEqual(
            second_detail.context["user_follow"].game,
            second_game
        )

    def test_unfollow_does_not_affect_other_games(self):
        second_game = Game.objects.create(
            title="Second Game",
            slug="second-game",
            developer="Second Studio",
            publisher="Second Publisher"
        )

        first_follow = GameFollow.objects.create(
            game=self.game,
            user=self.user
        )

        second_follow = GameFollow.objects.create(
            game=second_game,
            user=self.user
        )

        self.client.force_login(self.user)

        unfollow_url = reverse(
            "games:unfollow",
            kwargs={"pk": first_follow.pk}
        )

        response = self.client.post(unfollow_url)

        self.assertRedirects(response, self.detail_url + "#game-follow")

        self.assertFalse(
            GameFollow.objects.filter(pk=first_follow.pk).exists()
        )

        self.assertTrue(
            GameFollow.objects.filter(pk=second_follow.pk).exists()
        )
