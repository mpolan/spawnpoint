from django.db.models import (
    Avg, Case, F, FloatField, Value, When
)
from django.db.models.functions import Cast

from apps.games.models import Game

MIN_VOTES = 300.0 #?  m

def annotate_bayesian_ranking(queryset):
    global_average = (
        Game.objects.filter(
            igdb_game_type="Main Game",
            igdb_rating__isnull=False,
            igdb_rating_count__gt=0,
        ).aggregate(avg=Avg("igdb_rating"))["avg"]
    )

    if global_average is None:
        return queryset.annotate(
            bayesian_score=Value(None, output_field=FloatField())
        )

    C = float(global_average)
    m = MIN_VOTES

    v = Cast(F("igdb_rating_count"), FloatField())
    R = Cast(F("igdb_rating"), FloatField())

    score = (
        (v * R + Value(m * C))
        / (v + Value(m))
    )

    return queryset.annotate(
        bayesian_score=Case(
            When(
                igdb_rating__isnull=False,
                igdb_rating_count__gt=0,
                then=score,
            ),
            default=Value(None),
            output_field=FloatField(),
        )
    )

