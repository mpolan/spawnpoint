from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.games.models import Game
from .models import Comment, Post, PostMedia, PostReaction, Tag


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
