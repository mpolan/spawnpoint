from apps.accounts.models import User
from apps.games.models import Game, GameFollow, Review


def get_personalized_recommendations(user: User, limit=12):
    #? obserwacja +2, ocena rating - 3.
    if limit <= 0 or user is None or not user.is_authenticated or user.pk is None:
        return []

    followed_games = (
        GameFollow.objects.filter(user=user)
        .select_related("game")
        .prefetch_related("game__genres")
    )
    reviews = (
        Review.objects.filter(user=user)
        .select_related("game")
        .prefetch_related("game__genres")
    )

    genre_weights = {}
    known_game_ids = set()

    for follow in followed_games:
        known_game_ids.add(follow.game_id)
        for genre in follow.game.genres.all():
            genre_weights[genre.pk] = genre_weights.get(genre.pk, 0) + 2

    for review in reviews:
        known_game_ids.add(review.game_id)
        weight = review.rating - 3
        for genre in review.game.genres.all():
            genre_weights[genre.pk] = genre_weights.get(genre.pk, 0) + weight

    preferred_genre_ids = [
        genre_id for genre_id, weight in genre_weights.items() if weight > 0
    ]
    if not preferred_genre_ids:
        return []

    candidates = (
        Game.objects.filter(genres__pk__in=preferred_genre_ids)
        .exclude(pk__in=known_game_ids)
        .exclude(igdb_game_type__in=["DLC", "Expansion"])
        .distinct()
        .prefetch_related("genres")
    )

    scored_games = []
    for game in candidates:
        score = sum(genre_weights.get(genre.pk, 0) for genre in game.genres.all())
        if score > 0:
            scored_games.append((score, game))

    scored_games.sort(key=lambda item: (-item[0], item[1].title, item[1].pk))
    return [game for score, game in scored_games[:limit]]


def get_similar_games(game: Game, limit=6):
    if limit <= 0 or game is None or game.pk is None:
        return []

    genre_ids = {genre.pk for genre in game.genres.all()}
    if not genre_ids:
        return []

    candidates = (
        Game.objects.filter(genres__pk__in=genre_ids)
        .exclude(pk=game.pk)
        .exclude(igdb_game_type__in=["DLC", "Expansion"])
        .distinct()
        .prefetch_related("genres")
    )

    scored_games = []
    for candidate in candidates:
        candidate_genre_ids = {genre.pk for genre in candidate.genres.all()}
        common_genres = genre_ids & candidate_genre_ids
        all_genres = genre_ids | candidate_genre_ids
        score = len(common_genres) / len(all_genres)
        scored_games.append((score, candidate))

    scored_games.sort(key=lambda item: (-item[0], item[1].title, item[1].pk))
    return [candidate for score, candidate in scored_games[:limit]]
