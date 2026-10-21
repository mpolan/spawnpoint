from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from apps.accounts.models import User

class PlatformFamily(models.Model):
    name = models.CharField(max_length=50)
    slug = models.SlugField(unique=True)

    def __str__(self):
        return self.name
    
    class Meta:
        verbose_name_plural = "PlatformFamilies"

class Platform(models.Model):
    name = models.CharField(max_length=50)
    slug = models.SlugField(unique=True)

    igdb_id = models.PositiveBigIntegerField(unique=True, null=True, blank=True)
    family = models.ForeignKey(PlatformFamily, on_delete=models.PROTECT, null=True, blank=True)
    
    def __str__(self):
        return self.name
    
    class Meta:
        verbose_name_plural = "Plaforms"

class Genre(models.Model):
    name = models.CharField(max_length=50)
    slug = models.SlugField(unique=True)

    #* IGDB:
    igdb_id = models.PositiveBigIntegerField(unique=True, null=True, blank=True)
    def __str__(self):
            return self.name
    
    class Meta:
        verbose_name_plural = "Genres"


class Game(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(unique=True, max_length=255)
    description = models.TextField(blank=True)
    release_date = models.DateField(blank=True, null=True)
    cover_image = models.ImageField(
        upload_to="games/covers/",
        blank=True,
        null=True
    )
    platforms = models.ManyToManyField(Platform, related_name="games")
    genres = models.ManyToManyField(Genre, related_name="games")
    dlcs = models.ManyToManyField(
        "self", symmetrical=False, blank=True, related_name="dlc_for_games"
    )
    expansions = models.ManyToManyField(
        "self", symmetrical=False, blank=True, related_name="expansion_for_games"
    )
    developer = models.CharField(max_length=500)
    publisher = models.CharField(max_length=500)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # ==================== IGDB ====================

    igdb_id = models.PositiveBigIntegerField(unique=True,null=True, blank=True)
    igdb_rating = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    igdb_aggregated_rating = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    igdb_cover_id = models.CharField(max_length=100, blank=True)
    igdb_updated_at = models.DateTimeField(null=True, blank=True)
    igdb_synced_at = models.DateTimeField(null=True, blank=True)

    igdb_rating_count = models.PositiveIntegerField(null=True, blank=True)
    igdb_aggregated_rating_count = models.PositiveIntegerField(null=True, blank=True)

    steam_app_id = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)

    igdb_game_type = models.CharField(max_length=50, blank=True, db_index=True)

    def average_rating(self):
        ratings = self.reviews.values_list("rating", flat=True)
        return round(sum(ratings) / len(ratings), 1) if ratings else None

    def __str__(self):
        return self.title

    class Meta:
        ordering = ["-created_at"]
    
class Review(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reviews')
    rating = models.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    body = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
         return f'{self.user.username} - {self.game.title} ({self.rating} / 5)'
    
    class Meta:
        unique_together = ['game', 'user'] #? jedna recenzja gry per user
        ordering = ['-created_at']

class GameFollow(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name='follows')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='follows')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
         return f"{self.user.username} follows {self.game.title}"

    class Meta:
        unique_together = ['game', 'user'] #? Jeden follow tej samej gry per user
        ordering = ['-created_at']
