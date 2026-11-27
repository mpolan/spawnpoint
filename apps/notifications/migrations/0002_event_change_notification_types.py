from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="notification_type",
            field=models.CharField(
                choices=[
                    ("FR", "Zaproszenie do znajomych"),
                    ("FA", "Zaakceptowanie zaproszenia do znajomych"),
                    ("CR", "Zaproszenie do współorganizowania wydarzenia"),
                    ("CA", "Zaakceptowanie zaproszenia do współorganizowania wydarzenia"),
                    ("EC", "Anulowanie wydarzenia"),
                    ("OT", "Zmiana daty lub godziny terminu"),
                    ("OL", "Zmiana lokalizacji terminu"),
                    ("OC", "Anulowanie terminu"),
                    ("EU", "Edycja wydarzenia przez współorganizatora"),
                    ("ER", "Przypomnienie o wydarzeniu"),
                    ("PD", "Spadek ceny gry"),
                    ("GN", "Nowa aktualność o grze"),
                ],
                max_length=2,
            ),
        ),
    ]
