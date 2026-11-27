from io import StringIO
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.messages import INFO, SUCCESS, get_messages
from django.contrib.messages.storage.cookie import CookieStorage
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, close_old_connections, transaction
from django.test import Client, RequestFactory, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from apps.games.models import Game
from .management.commands.seed_posts import AUTHORS, SEED_TAG, TOPICS
from .models import Comment, Post, PostMedia, PostReaction, Tag


class PostListViewTests(TestCase):
    def test_empty_list_and_active_navigation(self):
        response = self.client.get(reverse("community:list"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "community/list.html")
        self.assertContains(response, "Nie ma jeszcze opublikowanych postów.")
        self.assertContains(response, '<a class="nav-link active" aria-current="location" href="/community/">Społeczność</a>', html=True)

    def test_only_published_posts_are_shown_and_content_is_escaped(self):
        author = get_user_model().objects.create_user(username="post-author", display_name="Autor wpisu")
        game = Game.objects.create(title="Gra wpisu", slug="post-game")
        Post.objects.create(author=author, game=game, title="Publiczny wpis", body='<script>alert("x")</script>', post_type="DI", status="PU")
        Post.objects.create(title="Bez autora", body="Zachowana treść", post_type="QE", status="PU")
        Post.objects.create(author=author, title="Tajny szkic", body="Nieopublikowana treść", post_type="DI")
        response = self.client.get(reverse("community:list"))
        self.assertContains(response, "Publiczny wpis")
        self.assertContains(response, "Dyskusja")
        self.assertContains(response, "Autor wpisu")
        self.assertContains(response, reverse("accounts:detail", args=[author.username]))
        self.assertContains(response, reverse("games:detail", args=[game.slug]))
        self.assertContains(response, "Usunięty użytkownik")
        self.assertNotContains(response, "Tajny szkic")
        self.assertNotContains(response, "Nieopublikowana treść")
        self.assertNotContains(response, '<script>alert("x")</script>')
        self.assertContains(response, "&lt;script&gt;")

    def test_pagination_with_equal_timestamps_is_stable(self):
        posts = Post.objects.bulk_create([
            Post(title=f"Wpis {index}", body="Treść", post_type="DI", status="PU")
            for index in range(16)
        ])
        Post.objects.all().update(created_at=timezone.now())
        response = self.client.get(reverse("community:list"), {"q": "Wpis"})
        self.assertEqual(len(response.context["posts"]), 15)
        self.assertEqual(response.context["posts"][0].pk, posts[-1].pk)
        self.assertContains(response, "Strona 1 z 2")
        self.assertContains(response, "q=Wpis&amp;page=2")
        second = self.client.get(reverse("community:list"), {"page": 2})
        self.assertEqual([post.pk for post in second.context["posts"]], [posts[0].pk])
        self.assertContains(second, "Poprzednia")
        self.assertNotContains(second, "Następna")

    def test_search_matches_published_titles_or_bodies_and_trims_query(self):
        matching = Post.objects.create(title="Portal wieczorem", body="Treść", post_type="DI", status="PU")
        body_match = Post.objects.create(title="Inny wpis", body="portal tylko w treści", post_type="DI", status="PU")
        Post.objects.create(title="Portal szkic", body="Ukryty wpis", post_type="DI")
        response = self.client.get(reverse("community:list"), {"q": "  pOrTaL  "})
        self.assertSetEqual(set(response.context["posts"]), {matching, body_match})
        self.assertEqual(response.context["q_value"], "pOrTaL")
        self.assertContains(response, 'value="pOrTaL"')
        self.assertContains(response, "Wyczyść")

    def test_search_has_separate_empty_state(self):
        response = self.client.get(reverse("community:list"), {"q": "Brak wyników"})
        self.assertContains(response, "Nie znaleziono postów pasujących do wyszukiwania.")
        self.assertNotContains(response, "Nie ma jeszcze opublikowanych postów.")
        response = self.client.get(reverse("community:list"), {"q": "   "})
        self.assertContains(response, "Nie ma jeszcze opublikowanych postów.")


class PostFilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="filter-owner")
        cls.other = get_user_model().objects.create_user(username="filter-other")
        cls.game = Game.objects.create(title="Pierwsza gra", slug="filter-game")
        cls.second_game = Game.objects.create(title="Druga gra", slug="second-filter-game")
        cls.private_game = Game.objects.create(title="Gra prywatnego szkicu", slug="secret-filter-game")
        cls.coop = Tag.objects.create(name="Wspólna gra", slug="filter-coop")
        cls.guide = Tag.objects.create(name="Wskazówki", slug="filter-guide")
        cls.private_tag = Tag.objects.create(name="Prywatny tag", slug="secret-filter-tag")
        cls.first = Post.objects.create(author=cls.owner, game=cls.game, title="Portal wspólne sesje", body="Treść", post_type="DI", status="PU")
        cls.first.tags.add(cls.coop, cls.guide)
        cls.second = Post.objects.create(author=cls.other, game=cls.second_game, title="Portal pytania", body="Treść", post_type="QE", status="PU")
        cls.second.tags.add(cls.guide)
        cls.draft = Post.objects.create(author=cls.owner, game=cls.game, title="Portal własny szkic", body="Treść", post_type="DI")
        cls.draft.tags.add(cls.coop)
        cls.secret = Post.objects.create(author=cls.other, game=cls.private_game, title="Portal cudzy szkic", body="Treść", post_type="DI")
        cls.secret.tags.add(cls.private_tag)
        cls.no_game = Post.objects.create(author=cls.owner, title="Bez gry", body="Treść", post_type="DI", status="PU")
        cls.no_game.tags.add(cls.guide)

    def test_title_game_and_multiple_tags_combine_without_duplicates(self):
        response = self.client.get(reverse("community:list"), {
            "title": "  pOrTaL  ", "game": self.game.slug, "tags": [self.coop.slug, self.guide.slug],
        })
        self.assertEqual(list(response.context["posts"]), [self.first])
        self.assertEqual(response.context["q_value"], "pOrTaL")
        self.assertContains(response, f'value="{self.game.slug}" selected')
        for tag in (self.coop, self.guide):
            self.assertContains(response, f'value="{tag.slug}" checked')

    def test_game_and_tags_work_independently(self):
        response = self.client.get(reverse("community:list"), {"game": self.game.slug})
        self.assertEqual(list(response.context["posts"]), [self.first])
        response = self.client.get(reverse("community:list"), {"tags": [self.coop.slug, self.guide.slug]})
        self.assertSetEqual(set(response.context["posts"]), {self.first, self.second, self.no_game})

    def test_type_combines_with_body_game_and_tags(self):
        guide = Post.objects.create(author=self.owner, game=self.game, title="Poradnik walki", body="Wskazówki do Elden Ring", post_type="GU", status="PU")
        guide.tags.add(self.coop, self.guide)
        response = self.client.get(reverse("community:list"), {
            "type": " GU ", "title": "elden", "game": self.game.slug,
            "tags": [self.coop.slug, self.guide.slug],
        })
        self.assertEqual(list(response.context["posts"]), [guide])
        self.assertEqual(response.context["type_value"], "GU")
        self.assertContains(response, 'value="GU" selected')
        self.assertEqual(list(response.context["post_types"]), list(Post.PostType.choices))

    def test_invalid_type_is_ignored_in_both_lists(self):
        self.client.force_login(self.owner)
        for route in ("community:list", "community:my-posts"):
            expected = set(self.client.get(reverse(route)).context["posts"])
            for value in ("XX", "gu", "   "):
                with self.subTest(route=route, value=value):
                    response = self.client.get(reverse(route), {"type": value})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.context["type_value"], "")
                    self.assertSetEqual(set(response.context["posts"]), expected)

    def test_my_posts_type_and_body_search_keep_own_drafts_private(self):
        Post.objects.filter(pk__in=[self.draft.pk, self.secret.pk]).update(post_type="GU", body="Elden Ring")
        self.client.force_login(self.owner)
        params = {"type": "GU", "title": "elden", "game": self.game.slug, "tags": self.coop.slug}
        response = self.client.get(reverse("community:my-posts"), params)
        self.assertEqual(list(response.context["posts"]), [self.draft])
        self.assertContains(response, 'value="GU" selected')
        response = self.client.get(reverse("community:list"), params)
        self.assertFalse(response.context["posts"])
        self.assertContains(response, "Nie znaleziono postów spełniających wybrane kryteria.")

    def test_choices_do_not_expose_other_users_draft_metadata(self):
        response = self.client.get(reverse("community:list"))
        self.assertNotIn(self.private_game, response.context["games"])
        self.assertNotIn(self.private_tag, response.context["tags"])
        self.client.force_login(self.owner)
        response = self.client.get(reverse("community:my-posts"), {"game": self.game.slug, "tags": [self.coop.slug]})
        self.assertSetEqual(set(response.context["posts"]), {self.first, self.draft})
        self.assertNotIn(self.second_game, response.context["games"])

    def test_unknown_filter_values_return_no_results(self):
        for field, value in (("game", "unknown-game"), ("tags", ["unknown-tag"])):
            with self.subTest(field=field):
                response = self.client.get(reverse("community:list"), {field: value})
                self.assertEqual(response.status_code, 200)
                self.assertFalse(response.context["posts"])
                self.assertContains(response, "Nie znaleziono postów spełniających wybrane kryteria.")
                self.assertContains(response, "Wyczyść")

    def test_pagination_preserves_game_and_all_selected_tags(self):
        posts = Post.objects.bulk_create([
            Post(author=self.owner, game=self.game, title=f"Seria {index}", body="Treść", post_type="GU", status="PU")
            for index in range(16)
        ])
        for post in posts:
            post.tags.add(self.coop, self.guide)
        params = {"type": "GU", "title": "Seria", "game": self.game.slug, "tags": [self.coop.slug, self.guide.slug]}
        response = self.client.get(reverse("community:list"), params)
        self.assertEqual(len(response.context["posts"]), 15)
        for parameter in ("type=GU", "title=Seria", f"game={self.game.slug}", f"tags={self.coop.slug}", f"tags={self.guide.slug}", "page=2"):
            self.assertContains(response, parameter)
        response = self.client.get(reverse("community:list"), {**params, "page": 2})
        self.assertEqual(len(response.context["posts"]), 1)


class PostDetailViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = get_user_model().objects.create_user(username="detail-author")
        cls.game = Game.objects.create(title="Gra posta", slug="detail-game")
        cls.post = Post.objects.create(
            author=cls.author, game=cls.game, title="Wybrany post",
            body="Początek\n\n" + "Długa treść. " * 50 + '\n<script>alert("test")</script>\nKoniec wpisu.',
            post_type="GU", status="PU",
        )
        cls.tag = Tag.objects.create(name="Porady", slug="porady")
        cls.post.tags.add(cls.tag)
        cls.other = Post.objects.create(title="Inny post", body="Inna treść", post_type="DI", status="PU")
        cls.draft = Post.objects.create(author=cls.author, title="Tajny szkic", body="Ukryta treść", post_type="DI")

    def test_published_post_is_selected_by_pk_with_full_escaped_content(self):
        response = self.client.get(reverse("community:detail", args=[self.post.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "community/detail.html")
        self.assertEqual(response.context["post"], self.post)
        for text in ("Wybrany post", "Poradnik", "Gra posta", "Porady", "Koniec wpisu.", "&lt;script&gt;"):
            self.assertContains(response, text)
        self.assertNotContains(response, "Inna treść")
        self.assertNotContains(response, '<script>alert("test")</script>')
        self.assertContains(response, reverse("accounts:detail", args=[self.author.username]))
        self.assertContains(response, reverse("games:detail", args=[self.game.slug]))

    def test_post_without_author_game_or_tags(self):
        response = self.client.get(reverse("community:detail", args=[self.other.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Usunięty użytkownik")
        self.assertContains(response, "Inna treść")

    def test_draft_is_visible_only_to_its_author(self):
        url = reverse("community:detail", args=[self.draft.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.author)
        self.assertEqual(self.client.get(url).status_code, 200)
        outsider = get_user_model().objects.create_user(username="draft-outsider")
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_missing_post_returns_404(self):
        self.assertEqual(self.client.get(reverse("community:detail", args=[999999])).status_code, 404)

    def test_list_titles_link_to_details(self):
        response = self.client.get(reverse("community:list"))
        self.assertContains(response, f'<a href="{reverse("community:detail", args=[self.post.pk])}">{self.post.title}</a>', html=True)


class CommentCrudTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="comment-owner")
        cls.reader = get_user_model().objects.create_user(username="comment-reader")
        cls.staff = get_user_model().objects.create_user(username="comment-staff", is_staff=True)
        cls.post = Post.objects.create(
            author=cls.owner, title="Post z komentarzami", body="Publiczna treść",
            post_type="DI", status="PU",
        )
        cls.draft = Post.objects.create(
            author=cls.owner, title="Prywatny szkic", body="Sekretna treść", post_type="DI",
        )
        cls.comment = Comment.objects.create(post=cls.post, author=cls.reader, body="Pierwszy komentarz")

    def test_detail_has_one_accessible_comment_field(self):
        self.client.force_login(self.reader)
        response = self.client.get(reverse("community:detail", args=[self.post.pk]))
        self.assertContains(response, 'name="body"', count=1)
        self.assertContains(response, 'for="id_body"')
        self.assertContains(response, 'id="id_body"')
        self.assertContains(response, 'maxlength="500"')
        self.assertContains(response, 'aria-describedby="id_body_helptext"')

    def test_create_assigns_user_and_post_and_redirects_to_comment(self):
        self.client.force_login(self.reader)
        response = self.client.post(reverse("community:add-comment", args=[self.post.pk]), {
            "body": "Nowy komentarz", "author": self.owner.pk, "post": self.draft.pk,
        })
        comment = Comment.objects.get(body="Nowy komentarz")
        self.assertEqual(comment.author, self.reader)
        self.assertEqual(comment.post, self.post)
        self.assertRedirects(response, reverse("community:detail", args=[self.post.pk]) + f"#comment-{comment.pk}")

    def test_invalid_create_preserves_value_errors_and_post_context(self):
        self.client.force_login(self.owner)
        for body in ("", " " * 4, "x" * 501):
            with self.subTest(body_length=len(body)):
                response = self.client.post(reverse("community:add-comment", args=[self.post.pk]), {"body": body})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].errors["body"])
                self.assertEqual(response.context["form"]["body"].value(), body)
                self.assertContains(response, 'name="body"', count=1)
                self.assertTrue(response.context["is_published"])
                self.assertFalse(response.context["is_draft"])
                self.assertTrue(response.context["can_manage_post"])
                self.assertContains(response, reverse("community:update-post", args=[self.post.pk]))
                self.assertEqual(Comment.objects.count(), 1)

    def test_drafts_reject_valid_and_invalid_comments_without_disclosure(self):
        for user in (self.owner, self.reader, self.staff):
            self.client.force_login(user)
            for body in ("Komentarz", "", "x" * 501):
                with self.subTest(user=user.username, body_length=len(body)):
                    response = self.client.post(reverse("community:add-comment", args=[self.draft.pk]), {"body": body})
                    self.assertEqual(response.status_code, 404)
                    self.assertNotContains(response, self.draft.body, status_code=404)
        self.assertFalse(Comment.objects.filter(post=self.draft).exists())

    def test_draft_detail_does_not_offer_comment_form(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("community:detail", args=[self.draft.pk]))
        self.assertNotContains(response, 'name="body"')
        self.assertContains(response, "Komentarze można dodawać po opublikowaniu posta.")

    def test_create_get_is_not_allowed_and_missing_post_returns_404(self):
        self.client.force_login(self.reader)
        response = self.client.get(reverse("community:add-comment", args=[self.post.pk]))
        self.assertEqual(response.status_code, 405)
        self.assertEqual(self.client.post(reverse("community:add-comment", args=[999999]), {"body": "Komentarz"}).status_code, 404)

    def test_anonymous_cannot_mutate_comments(self):
        for url in (
            reverse("community:add-comment", args=[self.post.pk]),
            reverse("community:update-comment", args=[self.comment.pk]),
            reverse("community:delete-comment", args=[self.comment.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, {"body": "Zmieniony"}).status_code, 302)
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.body, "Pierwszy komentarz")
        self.assertEqual(Comment.objects.count(), 1)

    def test_non_author_cannot_update_or_delete_comment(self):
        self.client.force_login(self.owner)
        for name in ("community:update-comment", "community:delete-comment"):
            url = reverse(name, args=[self.comment.pk])
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.post(url, {"body": "Zmiana"}).status_code, 404)
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.body, "Pierwszy komentarz")

    def test_author_and_staff_can_update_and_invalid_update_preserves_comment(self):
        url = reverse("community:update-comment", args=[self.comment.pk])
        for user in (self.reader, self.staff):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 200)
            response = self.client.post(url, {"body": ""})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["form"].errors)
            self.comment.refresh_from_db()
            self.assertTrue(self.comment.body)
            response = self.client.post(url, {"body": f"Zmiana {user.username}"})
            self.assertRedirects(response, reverse("community:detail", args=[self.post.pk]) + f"#comment-{self.comment.pk}")
            self.comment.refresh_from_db()
            self.assertEqual(self.comment.body, f"Zmiana {user.username}")

    def test_author_and_staff_delete_only_after_post_confirmation(self):
        for user in (self.reader, self.staff):
            comment = Comment.objects.create(post=self.post, author=self.reader, body="Do usunięcia")
            self.client.force_login(user)
            url = reverse("community:delete-comment", args=[comment.pk])
            response = self.client.get(url)
            self.assertTemplateUsed(response, "confirm_delete.html")
            self.assertTrue(Comment.objects.filter(pk=comment.pk).exists())
            response = self.client.post(url)
            self.assertRedirects(response, reverse("community:detail", args=[self.post.pk]) + "#comments")
            self.assertFalse(Comment.objects.filter(pk=comment.pk).exists())

    def test_comment_posts_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.reader)
        for url in (
            reverse("community:add-comment", args=[self.post.pk]),
            reverse("community:update-comment", args=[self.comment.pk]),
            reverse("community:delete-comment", args=[self.comment.pk]),
        ):
            self.assertEqual(client.post(url, {"body": "Zmiana"}).status_code, 403)
        self.assertEqual(Comment.objects.count(), 1)


class PostManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="post-owner")
        cls.outsider = get_user_model().objects.create_user(username="post-outsider")
        cls.staff = get_user_model().objects.create_user(username="post-staff", is_staff=True)
        cls.post = Post.objects.create(author=cls.owner, title="Wpis właściciela", body="Treść wpisu", post_type="DI")

    def url(self, action):
        return reverse(f"community:{action}-post", args=[self.post.pk])

    def test_publish_and_unpublish_are_idempotent(self):
        self.client.force_login(self.owner)
        for action, status, text in (
            ("publish", "PU", "Post został opublikowany."),
            ("unpublish", "DR", "Publikacja została cofnięta. Post zapisano jako szkic."),
        ):
            response = self.client.post(self.url(action))
            self.assertRedirects(response, reverse("community:detail", args=[self.post.pk]) + "#post-management")
            self.assertEqual([(m.level, str(m)) for m in get_messages(response.wsgi_request)], [(SUCCESS, text)])
            self.post.refresh_from_db()
            self.assertEqual(self.post.status, status)
            updated_at = self.post.updated_at
            response = self.client.post(self.url(action))
            self.assertEqual([m.level for m in get_messages(response.wsgi_request)], [INFO])
            self.post.refresh_from_db()
            self.assertEqual(self.post.updated_at, updated_at)
            self.client.get(response.url)  # Consume the message before the next action.

    def test_outsider_cannot_manage_published_posts_or_drafts(self):
        self.client.force_login(self.outsider)
        for status in ("DR", "PU"):
            Post.objects.filter(pk=self.post.pk).update(status=status)
            for action in ("update", "delete", "publish", "unpublish"):
                self.assertEqual(self.client.post(self.url(action), {"title": "Hacked"}).status_code, 404)
                self.assertEqual(self.client.get(self.url(action)).status_code, 404 if action in ("update", "delete") else 405)
            self.post.refresh_from_db()
            self.assertEqual(self.post.status, status)
            self.assertEqual(self.post.title, "Wpis właściciela")

    def test_anonymous_management_requires_login(self):
        urls = [self.url(action) for action in ("update", "delete", "publish", "unpublish")]
        urls.append(reverse("community:my-posts"))
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 302)
            self.assertEqual(self.client.post(url).status_code, 302)
        self.post.refresh_from_db()
        self.assertEqual(self.post.status, "DR")

    def test_publishing_requires_post_and_csrf(self):
        self.client.force_login(self.owner)
        for action in ("publish", "unpublish"):
            self.assertEqual(self.client.get(self.url(action)).status_code, 405)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        client.get(reverse("community:detail", args=[self.post.pk]))
        self.assertEqual(client.post(self.url("publish")).status_code, 403)
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.post(self.url("publish"), HTTP_X_CSRFTOKEN=token).status_code, 302)

    def test_edit_updates_the_same_post_and_preserves_owner_and_status(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url("update"))
        self.assertContains(response, f'action="{self.url("update")}"')
        self.assertContains(response, "Zapisz zmiany")
        count = Post.objects.count()
        response = self.client.post(self.url("update"), {
            "title": "Poprawiony tytuł", "body": "Nowa treść", "post_type": "GU",
            "author": self.outsider.pk, "status": "PU",
            "post_media-TOTAL_FORMS": "0", "post_media-INITIAL_FORMS": "0",
        })
        self.assertRedirects(response, reverse("community:detail", args=[self.post.pk]))
        self.assertEqual(Post.objects.count(), count)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, "Poprawiony tytuł")
        self.assertEqual(self.post.author, self.owner)
        self.assertEqual(self.post.status, "DR")

    def test_delete_requires_confirmation_post(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url("delete")).status_code, 200)
        self.assertTrue(Post.objects.filter(pk=self.post.pk).exists())
        response = self.client.post(self.url("delete"))
        self.assertRedirects(response, reverse("community:my-posts"))
        self.assertFalse(Post.objects.filter(pk=self.post.pk).exists())

    def test_management_buttons_are_visible_only_to_owner_and_staff(self):
        Post.objects.filter(pk=self.post.pk).update(status="PU")
        detail = reverse("community:detail", args=[self.post.pk])
        for user in (None, self.outsider, self.owner, self.staff):
            if user is None:
                self.client.logout()
            else:
                self.client.force_login(user)
            response = self.client.get(detail)
            assertion = self.assertContains if user in (self.owner, self.staff) else self.assertNotContains
            for action in ("update", "delete", "unpublish"):
                assertion(response, self.url(action))
            self.assertNotContains(response, self.url("publish"))

    def test_my_posts_excludes_other_authors(self):
        other = Post.objects.create(author=self.outsider, title="Cudzy szkic", body="Ukryta treść", post_type="DI")
        self.client.force_login(self.owner)
        response = self.client.get(reverse("community:my-posts"))
        self.assertContains(response, self.post.title)
        self.assertNotContains(response, other.title)

    def test_my_posts_has_own_heading_and_status_badges(self):
        Post.objects.create(author=self.owner, title="Publiczny wpis właściciela", body="Treść", post_type="DI", status="PU")
        self.client.force_login(self.owner)
        response = self.client.get(reverse("community:my-posts"))
        self.assertContains(response, "<h1>Moje posty</h1>", html=True)
        self.assertContains(response, "Twoje szkice i opublikowane wpisy.")
        self.assertContains(response, '<span class="status-label status-warning">Szkic</span>', html=True)
        self.assertContains(response, '<span class="status-label">Opublikowany</span>', html=True)
        public = self.client.get(reverse("community:list"))
        self.assertContains(public, "<h1>Społeczność</h1>", html=True)
        self.assertNotContains(public, '<span class="status-label">Opublikowany</span>', html=True)

    def test_my_posts_empty_state(self):
        self.client.force_login(self.outsider)
        response = self.client.get(reverse("community:my-posts"))
        self.assertContains(response, "Nie masz jeszcze żadnych postów. Utwórz pierwszy szkic.")
        self.assertNotContains(response, "Nie ma jeszcze opublikowanych postów.")

    def test_my_posts_search_keeps_own_drafts_and_excludes_others(self):
        matching = Post.objects.create(author=self.owner, title="Portal szkic", body="Treść", post_type="DI")
        Post.objects.create(author=self.outsider, title="Portal obcy", body="Treść", post_type="DI", status="PU")
        self.client.force_login(self.owner)
        response = self.client.get(reverse("community:my-posts"), {"q": "portal"})
        self.assertEqual(list(response.context["posts"]), [matching])
        self.assertContains(response, f'action="{reverse("community:my-posts")}"')
        self.assertContains(response, 'value="portal"')

    def test_create_button_saves_draft_and_edit_keeps_save_changes(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("community:create-post"))
        self.assertContains(response, '<button class="btn btn-accent" type="submit">Zapisz szkic</button>', html=True)
        response = self.client.get(self.url("update"))
        self.assertContains(response, '<button class="btn btn-accent" type="submit">Zapisz zmiany</button>', html=True)

    def test_staff_can_view_edit_publish_unpublish_and_delete_another_authors_post(self):
        self.client.force_login(self.staff)
        detail = reverse("community:detail", args=[self.post.pk])
        response = self.client.get(detail)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.url("publish"))
        self.assertContains(response, self.url("update"))
        self.assertEqual(self.client.get(self.url("update")).status_code, 200)
        response = self.client.post(self.url("update"), {
            "title": "Poprawka moderatora", "body": "Poprawiona treść", "post_type": "DI",
            "post_media-TOTAL_FORMS": "0", "post_media-INITIAL_FORMS": "0",
        })
        self.assertRedirects(response, detail)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, "Poprawka moderatora")
        self.assertEqual(self.post.author, self.owner)
        for action, status in (("publish", "PU"), ("unpublish", "DR")):
            self.assertRedirects(self.client.post(self.url(action)), detail + "#post-management")
            self.post.refresh_from_db()
            self.assertEqual(self.post.status, status)
        self.assertEqual(self.client.get(self.url("delete")).status_code, 200)
        self.assertRedirects(self.client.post(self.url("delete")), reverse("community:my-posts"))
        self.assertFalse(Post.objects.filter(pk=self.post.pk).exists())

    def test_staff_can_manage_posts_without_an_author(self):
        Post.objects.filter(pk=self.post.pk).update(author=None)
        self.client.force_login(self.staff)
        detail = reverse("community:detail", args=[self.post.pk])
        self.assertContains(self.client.get(detail), self.url("publish"))
        for action, status in (("publish", "PU"), ("unpublish", "DR")):
            self.assertRedirects(self.client.post(self.url(action)), detail + "#post-management")
            self.post.refresh_from_db()
            self.assertEqual(self.post.status, status)
            self.assertIsNone(self.post.author_id)


@skipUnlessDBFeature("has_select_for_update")
class PostPublicationConcurrencyTests(TransactionTestCase):
    def test_concurrent_state_changes_apply_once(self):
        from .views import PostPublishView, PostUnPublishView

        owner = get_user_model().objects.create_user(username="concurrent-owner")
        for view, initial, expected in (
            (PostPublishView, "DR", "PU"), (PostUnPublishView, "PU", "DR"),
        ):
            with self.subTest(view=view.__name__):
                post = Post.objects.create(author=owner, title="Równoległy wpis", body="Treść", post_type="DI", status=initial)
                barrier = Barrier(2)

                def change_status():
                    close_old_connections()
                    try:
                        request = RequestFactory().post("/community/action/")
                        request.user = owner
                        request._messages = CookieStorage(request)
                        barrier.wait(timeout=10)
                        response = view.as_view()(request, pk=post.pk)
                        return response.status_code, [m.level for m in get_messages(request)]
                    finally:
                        close_old_connections()

                with ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(lambda _: change_status(), range(2)))
                self.assertEqual(sorted(levels[0] for _, levels in results), sorted([SUCCESS, INFO]))
                self.assertTrue(all(status == 302 for status, _ in results))
                post.refresh_from_db()
                self.assertEqual(post.status, expected)


class CommunityModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = get_user_model().objects.create_user(username="community-author")
        cls.game = Game.objects.create(title="Community game", slug="community-game")
        cls.post = Post.objects.create(
            author=cls.author, game=cls.game, title="Szukamy graczy",
            body="Spotkanie dla nowych graczy.", post_type=Post.PostType.LFG,
        )

    def test_shared_tags_and_optional_game(self):
        tag = Tag.objects.create(name="Kooperacja", slug="kooperacja")
        other = Post.objects.create(
            author=self.author, title="Dyskusja", body="Treść",
            post_type=Post.PostType.DISCUSSION,
        )
        self.post.tags.add(tag)
        other.tags.add(tag)
        self.assertSetEqual(set(tag.posts.all()), {self.post, other})
        other.full_clean()
        self.assertIsNone(other.game_id)
        self.assertEqual(other.status, Post.StatusType.DRAFT)
        tag.delete()
        self.assertTrue(Post.objects.filter(pk=self.post.pk).exists())
        self.assertFalse(self.post.tags.exists())

    def test_one_reaction_per_user_even_if_types_differ(self):
        PostReaction.objects.create(post=self.post, user=self.author, reaction_type="LI")
        duplicate = PostReaction(post=self.post, user=self.author, reaction_type=PostReaction.ReactionType.DISLIKE)
        with self.assertRaises(ValidationError):
            duplicate.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            duplicate.save()
        other = get_user_model().objects.create_user(username="community-reader")
        PostReaction.objects.create(post=self.post, user=other, reaction_type=PostReaction.ReactionType.DISLIKE)
        self.assertEqual(self.post.post_reactions.count(), 2)

    def test_deleting_author_keeps_content_but_removes_their_reactions(self):
        comment = Comment.objects.create(post=self.post, author=self.author, body="Komentarz")
        PostReaction.objects.create(post=self.post, user=self.author, reaction_type="LI")
        self.author.delete()
        self.post.refresh_from_db()
        comment.refresh_from_db()
        self.assertIsNone(self.post.author_id)
        self.assertIsNone(comment.author_id)
        # SET_NULL preserves existing content, while blank=False still requires
        # an author when validating input for a new or edited post.
        with self.assertRaises(ValidationError) as error:
            self.post.full_clean()
        self.assertEqual(set(error.exception.message_dict), {"author"})
        comment.full_clean()
        self.assertFalse(PostReaction.objects.exists())

    def test_deleting_game_keeps_post(self):
        self.game.delete()
        self.post.refresh_from_db()
        self.assertIsNone(self.post.game_id)

    def test_deleting_post_cascades_without_deleting_shared_entities(self):
        tag = Tag.objects.create(name="RPG", slug="rpg")
        self.post.tags.add(tag)
        Comment.objects.create(post=self.post, author=self.author, body="Komentarz")
        PostReaction.objects.create(post=self.post, user=self.author, reaction_type="LI")
        PostMedia.objects.create(post=self.post, image="posts/media/example.png")
        self.post.delete()
        for model in (Comment, PostReaction, PostMedia):
            self.assertFalse(model.objects.exists())
        self.assertTrue(Tag.objects.filter(pk=tag.pk).exists())
        self.assertTrue(Game.objects.filter(pk=self.game.pk).exists())
        self.assertTrue(get_user_model().objects.filter(pk=self.author.pk).exists())

    def test_media_order_is_stable_with_tied_positions(self):
        first = PostMedia.objects.create(post=self.post, image="posts/media/first.png", position=2)
        second = PostMedia.objects.create(post=self.post, image="posts/media/second.png", position=0)
        third = PostMedia.objects.create(post=self.post, image="posts/media/third.png", position=2)
        self.assertEqual(list(self.post.post_media.all()), [second, first, third])
        second.full_clean()  # A caption is optional.

    def test_media_requires_image_and_nonnegative_position(self):
        media = PostMedia(post=self.post, position=-1)
        with self.assertRaises(ValidationError) as error:
            media.full_clean()
        self.assertIn("image", error.exception.message_dict)
        self.assertIn("position", error.exception.message_dict)
        with self.assertRaises(IntegrityError), transaction.atomic():
            PostMedia.objects.create(post=self.post, image="posts/media/negative.png", position=-1)

    def test_invalid_post_and_reaction_choices_are_rejected(self):
        self.post.post_type = "XX"
        self.post.status = "XX"
        with self.assertRaises(ValidationError) as error:
            self.post.full_clean()
        self.assertIn("post_type", error.exception.message_dict)
        self.assertIn("status", error.exception.message_dict)
        with self.assertRaises(ValidationError):
            PostReaction(post=self.post, user=self.author, reaction_type="XX").full_clean()

    def test_tag_slug_is_unique(self):
        Tag.objects.create(name="Pierwszy", slug="shared-slug")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Tag.objects.create(name="Drugi", slug="shared-slug")

    def test_tag_name_is_case_insensitively_unique(self):
        Tag.objects.create(name="Kooperacja", slug="kooperacja")
        for name in ("Kooperacja", "kooperacja", "KOOPERACJA"):
            with self.subTest(name=name):
                duplicate = Tag(name=name, slug="inny-slug")
                with self.assertRaises(ValidationError):
                    duplicate.full_clean()
                with self.assertRaises(IntegrityError), transaction.atomic():
                    duplicate.save()

    def test_tag_slug_accepts_full_name_length(self):
        tag = Tag(name="a" * 100, slug="a" * 100)
        tag.full_clean()
        tag.save()
        tag.refresh_from_db()
        self.assertEqual(len(tag.slug), 100)

    def test_tag_slug_rejects_more_than_one_hundred_characters(self):
        tag = Tag(name="Długi tag", slug="a" * 101)
        with self.assertRaises(ValidationError) as error:
            tag.full_clean()
        self.assertIn("slug", error.exception.message_dict)


@override_settings(DEBUG=True)
class SeedPostsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        for username in AUTHORS:
            get_user_model().objects.create_user(username=username)
        Game.objects.bulk_create([
            Game(title=name, slug=f"local-{igdb_id}", igdb_id=igdb_id)
            for igdb_id, name, *_ in TOPICS if igdb_id is not None
        ])

    def seed(self):
        call_command("seed_posts", stdout=StringIO())

    def test_scenarios_cover_types_statuses_relations_and_long_content(self):
        games_before = list(Game.objects.order_by("pk").values())
        self.seed()
        self.assertEqual(Post.objects.count(), 50)
        self.assertEqual(Post.objects.filter(status="PU").count(), 40)
        self.assertEqual(Post.objects.filter(status="DR", author__username="michal").count(), 10)
        for post_type in Post.PostType.values:
            self.assertEqual(Post.objects.filter(post_type=post_type, status="PU").count(), 8)
        self.assertEqual(Post.objects.filter(author=None).count(), 1)
        self.assertEqual(Post.objects.filter(game=None).count(), 10)
        self.assertTrue(Comment.objects.exists())
        self.assertSetEqual(set(PostReaction.objects.values_list("reaction_type", flat=True)), {"LI", "DI"})
        self.assertTrue(any(len(body) > 400 for body in Post.objects.values_list("body", flat=True)))
        self.assertEqual(list(Game.objects.order_by("pk").values()), games_before)
        for post in Post.objects.all():
            post.full_clean(exclude=["author"] if post.author_id is None else None)
            self.assertTrue(post.tags.filter(slug=SEED_TAG).exists())
        for model in (Comment, PostReaction, Tag):
            for obj in model.objects.all():
                obj.full_clean()

    def test_rerun_preserves_ids_other_content_and_accounts(self):
        self.seed()
        post = Post.objects.filter(status="PU").first()
        original_body = post.body
        Post.objects.filter(pk=post.pk).update(body="Changed demo", status="DR")
        other = Post.objects.create(
            title=post.title, author=get_user_model().objects.get(username="michal"),
            body="My own post", post_type="DI", status="PU",
        )
        comment = Comment.objects.create(post=post, author=other.author, body="My own comment")
        models = (Post, Tag, Comment, PostReaction)
        ids = {model: set(model.objects.values_list("pk", flat=True)) for model in models}
        accounts_before = list(get_user_model().objects.order_by("pk").values())
        self.seed()
        for model in models:
            self.assertSetEqual(set(model.objects.values_list("pk", flat=True)), ids[model])
        post.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(post.body, original_body)
        self.assertEqual(post.status, "PU")
        self.assertEqual(other.body, "My own post")
        self.assertTrue(Comment.objects.filter(pk=comment.pk).exists())
        self.assertEqual(list(get_user_model().objects.order_by("pk").values()), accounts_before)

    def test_reuses_existing_tag_case_insensitively(self):
        tag = Tag.objects.create(name="KOOPERACJA", slug="existing-coop-tag")
        self.seed()
        self.assertEqual(Tag.objects.filter(name__iexact="kooperacja").count(), 1)
        self.assertTrue(tag.posts.exists())

    def test_rerun_refreshes_comment_dates_without_duplicates(self):
        self.seed()
        comment = Comment.objects.select_related("post").first()
        post = comment.post
        Post.objects.filter(pk=post.pk).update(edited_at=timezone.now())
        Comment.objects.filter(pk=comment.pk).update(edited_at=timezone.now())
        comment_ids = set(Comment.objects.values_list("pk", flat=True))
        later = timezone.now() + timedelta(days=3)
        with patch("apps.community.management.commands.seed_posts.timezone.now", return_value=later):
            self.seed()
        self.assertSetEqual(set(Comment.objects.values_list("pk", flat=True)), comment_ids)
        comment.refresh_from_db()
        post.refresh_from_db()
        self.assertGreater(comment.created_at, post.created_at)
        self.assertEqual(comment.updated_at, comment.created_at)
        self.assertIsNone(comment.edited_at)
        self.assertIsNone(post.edited_at)

    def test_missing_user_leaves_no_partial_data(self):
        get_user_model().objects.filter(username="michal").delete()
        with self.assertRaisesMessage(CommandError, "seed_accounts"):
            self.seed()
        self.assertFalse(Post.objects.exists())
        self.assertFalse(Tag.objects.exists())

    def test_missing_igdb_game_leaves_no_partial_data(self):
        Game.objects.filter(igdb_id=1942).delete()
        with self.assertRaisesMessage(CommandError, "sync_top_games"):
            self.seed()
        self.assertFalse(Post.objects.exists())
        self.assertFalse(Tag.objects.exists())

    @override_settings(DEBUG=False)
    def test_requires_debug(self):
        with self.assertRaisesMessage(CommandError, "DEBUG=True"):
            self.seed()
        self.assertFalse(Post.objects.exists())

    def test_published_posts_fill_three_pages_without_drafts(self):
        self.seed()
        # HTTP rendering does not need the seed-only DEBUG=True override or its toolbar.
        with self.settings(DEBUG=False):
            pages = [self.client.get(reverse("community:list"), {"page": page}) for page in (1, 2, 3)]
        self.assertEqual([len(page.context["posts"]) for page in pages], [15, 15, 10])
        seen = []
        for page in pages:
            self.assertEqual(page.status_code, 200)
            self.assertTrue(all(post.status == "PU" for post in page.context["posts"]))
            seen.extend(post.pk for post in page.context["posts"])
        self.assertEqual(len(set(seen)), 40)
