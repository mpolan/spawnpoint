from django.db import migrations, models
from django.utils import timezone


def mark_existing_publications(apps, schema_editor):
    Article = apps.get_model("news", "Article")
    Article.objects.using(schema_editor.connection.alias).filter(status="PU").update(
        followers_notification_processed_at=timezone.now(),
    )


class Migration(migrations.Migration):
    dependencies = [
        ("news", "0003_alter_article_source"),
    ]

    operations = [
        migrations.AddField(
            model_name="article",
            name="followers_notification_processed_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.RunPython(mark_existing_publications, migrations.RunPython.noop),
    ]
