
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.games.models import Game
from .igdb_client import IGDBClient


class IGDBImportError(Exception):
    """Error during IGDB game synchronization."""
    pass


def sync_igdb_game(
    igdb_id: int,
    local_game_id: int | None = None
) -> Game:

    # ============ FETCH IGDB DATA ============

    client = IGDBClient()
    igdb_data = client.get_game(igdb_id)

    if igdb_data is None:
        raise IGDBImportError(
            f"Game with IGDB ID {igdb_id} was not found."
        )

    if igdb_data.get("id") != igdb_id:
        raise IGDBImportError("IGDB returned an unexpected game ID.")

    # ============ PREPARE DATA ============

    updates = {
        "igdb_id": igdb_id,
        "igdb_synced_at": timezone.now(),
    }

    # Ratings
    rating = igdb_data.get("rating")
    if rating is not None:
        updates["igdb_rating"] = Decimal(
            str(rating)
        ).quantize(Decimal("0.01"))

    aggregated_rating = igdb_data.get("aggregated_rating")
    if aggregated_rating is not None:
        updates["igdb_aggregated_rating"] = Decimal(
            str(aggregated_rating)
        ).quantize(Decimal("0.01"))

    # Cover
    cover = igdb_data.get("cover") or {}
    image_id = cover.get("image_id")

    if image_id:
        updates["igdb_cover_id"] = image_id

    # IGDB update timestamp
    updated_at = igdb_data.get("updated_at")

    if updated_at is not None:
        updates["igdb_updated_at"] = datetime.fromtimestamp(
            updated_at,
            tz=dt_timezone.utc
        )

    # ============ DATABASE TRANSACTION ============

    with transaction.atomic():

        game = (
            Game.objects.select_for_update()
            .filter(igdb_id=igdb_id)
            .first()
        )

        # First synchronization of an existing local game
        if game is None:

            if local_game_id is None:
                raise IGDBImportError(
                    "Local game not found. "
                    "Provide local_game_id for the first import."
                )

            game = (
                Game.objects.select_for_update()
                .filter(pk=local_game_id)
                .first()
            )

            if game is None:
                raise IGDBImportError(
                    f"Local Game ID {local_game_id} does not exist."
                )

            if game.igdb_id not in (None, igdb_id):
                raise IGDBImportError(
                    "This local game is already linked "
                    "to a different IGDB ID."
                )

        elif (
            local_game_id is not None
            and game.pk != local_game_id
        ):
            raise IGDBImportError(
                "IGDB ID is already linked to another local game."
            )

        # ============ UPDATE GAME ============

        for field, value in updates.items():
            setattr(game, field, value)

        game.save(update_fields=list(updates.keys()))

    return game
