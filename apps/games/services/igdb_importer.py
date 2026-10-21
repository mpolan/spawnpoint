
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.games.models import Game, Genre, Platform
from .igdb_client import IGDBClient


class IGDBImportError(Exception):
    """Error during IGDB game synchronization."""
    pass


def sync_igdb_game(
    igdb_id: int,
    local_game_id: int | None = None,
    *,
    with_addons: bool = True,
) -> Game:
    """Synchronize a game and, optionally, its one-level add-ons."""
    client = IGDBClient()
    igdb_data = client.get_game(igdb_id)
    if igdb_data is None:
        raise IGDBImportError(f"Game with IGDB ID {igdb_id} was not found.")
    if igdb_data.get("id") != igdb_id:
        raise IGDBImportError("IGDB returned an unexpected game ID.")

    addon_data = {"dlcs": [], "expansions": []}
    if with_addons:
        # Fetch and validate every response before changing the database. A
        # failed/incomplete fetch must never clear previously saved relations.
        for relation in addon_data:
            # IGDB omits empty relationship fields from game responses.
            ids = igdb_data.get(relation) or []
            if not isinstance(ids, list):
                raise IGDBImportError(f"IGDB returned invalid {relation}.")
            for addon_id in dict.fromkeys(ids):
                if not isinstance(addon_id, int) or addon_id <= 0:
                    raise IGDBImportError(f"IGDB returned an invalid {relation} ID.")
                if addon_id == igdb_id:
                    continue
                data = client.get_game(addon_id)
                if data is None or data.get("id") != addon_id:
                    raise IGDBImportError(
                        f"Could not fetch IGDB game {addon_id} listed in {relation}."
                    )
                addon_data[relation].append((addon_id, data))

    game = _sync_igdb_game_data(igdb_id, igdb_data, local_game_id)
    if with_addons:
        imported = {"dlcs": [], "expansions": []}
        for relation, games in addon_data.items():
            for addon_id, data in games:
                imported[relation].append(
                    _sync_igdb_game_data(addon_id, data)
                )

        # Keep both relation sets consistent as one short database operation.
        with transaction.atomic():
            game = Game.objects.select_for_update().get(pk=game.pk)
            game.dlcs.set(imported["dlcs"])
            game.expansions.set(imported["expansions"])

    return game


def _sync_igdb_game_data(
    igdb_id: int,
    igdb_data: dict,
    local_game_id: int | None = None,
) -> Game:
    """Import one already-fetched game using the standard conflict checks."""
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

    rating_count = igdb_data.get("rating_count")

    if rating_count is not None:
        updates["igdb_rating_count"] = rating_count


    aggregated_rating = igdb_data.get("aggregated_rating")

    if aggregated_rating is not None:
        updates["igdb_aggregated_rating"] = Decimal(
            str(aggregated_rating)
        ).quantize(Decimal("0.01"))

    aggregated_rating_count = igdb_data.get("aggregated_rating_count")

    if aggregated_rating_count is not None:
        updates["igdb_aggregated_rating_count"] = aggregated_rating_count
        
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

    # Release date
    release_timestamp = igdb_data.get("first_release_date")

    release_date = (
        datetime.fromtimestamp(
            release_timestamp,
            tz=dt_timezone.utc
        ).date()
        if release_timestamp is not None
        else None
    )

    # Developers and publishers
    involved_companies = igdb_data.get("involved_companies") or []

    developer_names = []
    publisher_names = []

    for el in involved_companies:
        company = el.get("company") or {}
        name = company.get("name")

        if not name:
            continue

        if el.get("developer"):
            developer_names.append(name)

        if el.get("publisher"):
            publisher_names.append(name)

    developers = ", ".join(dict.fromkeys(developer_names))
    publishers = ", ".join(dict.fromkeys(publisher_names))

    # Steam ID:
    external_games = igdb_data.get("external_games") or []

    steam_ids = set()

    for el in external_games:
        uid = el.get("uid")
        source = el.get("external_game_source")

        if source == 1 and uid and str(uid).isdigit():
            steam_ids.add(int(uid))

    steam_app_id = (
        next(iter(steam_ids))
        if len(steam_ids) == 1
        else None
    )

    # Game Type
    game_type = igdb_data.get("game_type") or {}

    if game_type.get("type"):
        updates["igdb_game_type"] = game_type["type"]
    # ============ DATABASE TRANSACTION ============

    with transaction.atomic():

        game = (
            Game.objects.select_for_update()
            .filter(igdb_id=igdb_id)
            .first()
        )

        created_new_game = False

        if game is None:

            # ===== CREATE NEW GAME =====
            if local_game_id is None:

                title = igdb_data.get("name")
                slug = igdb_data.get("slug")

                if not title or not slug:
                    raise IGDBImportError(
                        "IGDB game is missing name or slug."
                    )

                if Game.objects.filter(slug=slug).exists():
                    raise IGDBImportError(
                        f"Game with slug '{slug}' already exists. "
                        "Use --local-id to link the existing game."
                    )

                game = Game.objects.create(
                    title=title,
                    slug=slug,
                    description=igdb_data.get("summary") or "",
                    release_date=release_date,
                    developer=developers,
                    publisher=publishers,
                    steam_app_id=steam_app_id,
                    **updates,
                )

                created_new_game = True

                # ===== GENRES =====
                genres = []
                for data in igdb_data.get("genres") or []:
                    genre = Genre.objects.filter(
                        igdb_id=data["id"]
                    ).first()

                    if genre is None:
                        genre = Genre.objects.filter(
                            slug=data['slug']
                        ).first()

                        if genre is not None:
                            if genre.igdb_id is None and genre.name == data['name']:
                                genre.igdb_id = data['id']
                                genre.save(update_fields=['igdb_id'])
                            else:
                                raise IGDBImportError(f"Genre slug conflict ({data['slug']})")
                        else:
                            genre = Genre.objects.create(
                                igdb_id=data["id"],
                                name=data["name"],
                                slug=data["slug"],
                            )
                    genres.append(genre)

                game.genres.set(genres)

                # ===== PLATFORMS =====
                platforms = []

                for data in igdb_data.get("platforms") or []:
                    platform = Platform.objects.filter(
                        igdb_id=data["id"]
                    ).first()

                    if platform is None:
                        platform = Platform.objects.filter(
                            slug=data['slug']
                        ).first()

                        if platform is not None:
                            if platform.igdb_id is None and platform.name == data['name']:
                                platform.igdb_id = data['id']
                                platform.save(update_fields=['igdb_id'])
                            else:
                                raise IGDBImportError(f"Platform slug conflict ({data['slug']})")
                        else:
                            platform = Platform.objects.create(
                                igdb_id=data["id"],
                                name=data["name"],
                                slug=data["slug"],
                            )
                    platforms.append(platform)

                game.platforms.set(platforms)

            # ===== LINK EXISTING LOCAL GAME =====
            else:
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

        # ============ UPDATE EXISTING GAME ============
        if not created_new_game:

            if game.steam_app_id is None and steam_app_id is not None:
                updates["steam_app_id"] = steam_app_id

            for field, value in updates.items():
                setattr(game, field, value)

            game.save(update_fields=list(updates.keys()))

    return game
