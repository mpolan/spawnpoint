from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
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
        response = self.client.get(reverse("community:list"), {"q": "test"})
        self.assertEqual(len(response.context["posts"]), 15)
        self.assertEqual(response.context["posts"][0].pk, posts[-1].pk)
        self.assertContains(response, "Strona 1 z 2")
        self.assertContains(response, "q=test&amp;page=2")
        second = self.client.get(reverse("community:list"), {"page": 2})
        self.assertEqual([post.pk for post in second.context["posts"]], [posts[0].pk])
        self.assertContains(second, "Poprzednia")
        self.assertNotContains(second, "Następna")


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

    def test_draft_is_not_public_even_to_logged_in_author(self):
        url = reverse("community:detail", args=[self.draft.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.author)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_missing_post_returns_404(self):
        self.assertEqual(self.client.get(reverse("community:detail", args=[999999])).status_code, 404)

    def test_list_titles_link_to_details(self):
        response = self.client.get(reverse("community:list"))
        self.assertContains(response, f'<a href="{reverse("community:detail", args=[self.post.pk])}">{self.post.title}</a>', html=True)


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
