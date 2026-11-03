from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Article


class ArticleTitleTests(TestCase):
    def article(self, source, title):
        return Article(
            source=source, title=title,
            external_id="123" if source == Article.SourceType.STEAM else None,
            source_url="https://example.com/news" if source == Article.SourceType.STEAM else "",
        )

    def test_empty_and_whitespace_titles_fail_validation_for_both_sources(self):
        for source in Article.SourceType.values:
            for title in ("", " ", "\t\n"):
                with self.subTest(source=source, title=title):
                    with self.assertRaises(ValidationError) as error:
                        self.article(source, title).full_clean()
                    self.assertIn("title", error.exception.message_dict)

    def test_database_rejects_empty_and_whitespace_titles_without_full_clean(self):
        for source in Article.SourceType.values:
            for title in ("", " ", "\t\n"):
                with self.subTest(source=source, title=title):
                    with self.assertRaises(IntegrityError), transaction.atomic():
                        self.article(source, title).save()

    def test_valid_titles_can_be_saved_for_both_sources(self):
        for source in Article.SourceType.values:
            with self.subTest(source=source):
                article = self.article(source, "Aktualizacja gry")
                article.full_clean()
                article.save()
        self.assertEqual(Article.objects.count(), 2)
