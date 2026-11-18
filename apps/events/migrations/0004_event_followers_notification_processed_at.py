from django.db import migrations, models
from django.utils import timezone


def mark_existing_publications(apps, schema_editor):
    Event = apps.get_model("events", "Event")
    Event.objects.using(schema_editor.connection.alias).filter(status="PU").update(
        followers_notification_processed_at=timezone.now(),
    )


class Migration(migrations.Migration):
    dependencies = [
        ("events", "0003_eventcoorganizer_role"),
    ]

    operations = [
        migrations.AddField(
            model_name="event",
            name="followers_notification_processed_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.RunPython(mark_existing_publications, migrations.RunPython.noop),
    ]
