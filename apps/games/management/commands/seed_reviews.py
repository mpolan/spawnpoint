from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.games.models import Game, GameFollow, Review
from apps.games.services.ranking import annotate_bayesian_ranking


REVIEWERS = ("anna", "kuba", "ola", "kasia")
# Four distinct opinions per game, in REVIEWERS order. Ratings use the app's 1–5 scale.
REVIEW_DATA = {
    1020: (
        (4, "Najbardziej lubię zmianę bohaterów w trakcie fabuły. Los Santos nadal robi wrażenie, choć część misji jest mocno liniowa."),
        (4, "Świetny sandbox na krótkie sesje po pracy. Najwięcej czasu spędzam na jeżdżeniu po mieście i odkrywaniu drobnych szczegółów."),
        (5, "Wspólne napady ze znajomymi to dla mnie najlepsza część GTA Online. Warto wcześniej ustalić role i grać z komunikacją głosową."),
        (3, "Doceniam rozmach i dialogi, ale nie zawsze odpowiada mi humor. Wolę spokojną eksplorację od kolejnych strzelanin."),
    ),
    1942: (
        (5, "Zadania poboczne zapamiętałam równie dobrze jak główną historię. Szczególnie podoba mi się to, że wybory rzadko mają oczywistą odpowiedź."),
        (4, "Świat i muzyka są świetne, walka nieco mniej mnie przekonuje. Mimo to regularnie wracam, żeby dokończyć kolejne zlecenie."),
        (5, "Bardzo lubię przygotowania do walki i polowanie na potwory. Najlepiej grało mi się bez pośpiechu, z czasem na dialogi i eksplorację."),
        (5, "Historia Geralta wciągnęła mnie na długie wieczory. Po zakończeniu nadal miałam ochotę sprawdzać małe wioski i rozmawiać z mieszkańcami."),
    ),
    72: (
        (5, "Zagadki uczą zasad bez długich instrukcji, a dialogi świetnie rozładowują napięcie. Kampanię skończyłam z uśmiechem."),
        (5, "Jedna z niewielu gier, w których rozwiązanie naprawdę daje poczucie odkrycia. Projekt komór testowych jest bardzo czytelny."),
        (5, "Tryb kooperacyjny wymaga rozmowy i zaufania. Idealna gra na wspólny wieczór, nawet jeśli kilka razy zrzucimy się nawzajem w przepaść."),
        (4, "Lubię humor i satysfakcję z rozwiązywania zagadek. Przy trudniejszych komorach musiałam zrobić przerwę, ale powrót zwykle pomagał."),
    ),
    472: (
        (5, "W Skyrim zawsze schodzę z głównej ścieżki. Budowanie własnej postaci i odkrywanie kolejnych historii nadal sprawia mi dużo frajdy."),
        (4, "Swoboda eksploracji jest ogromna, ale interfejs i walka zdążyły się zestarzeć. Z modami to wciąż dobry wybór na dłuższy powrót."),
        (4, "Najbardziej podoba mi się podróżowanie bez szybkiej podróży. Po drodze trafia się więcej ciekawych sytuacji niż przy realizowaniu samej listy zadań."),
        (5, "Spokojne zwiedzanie, zbieranie składników i własny dom to moje ulubione zajęcia. Nie trzeba ciągle ratować świata, żeby dobrze się bawić."),
    ),
    732: (
        (4, "Historia CJ-a ma świetne tempo i dużo zapadających w pamięć postaci. Sterowanie bywa dziś niewygodne, ale klimat nadal działa."),
        (5, "Wracam dla radia i różnorodności mapy. Przejazd między miastami jest dla mnie równie przyjemny jak wykonywanie misji."),
        (4, "Dużo swobody i kilka naprawdę wymagających zadań. Dobrze wspominam rozwijanie umiejętności bohatera, gorzej niektóre misje pojazdami."),
        (4, "To przede wszystkim sentymentalna podróż. Starsza oprawa mi nie przeszkadza, chociaż przydałoby się więcej współczesnych udogodnień."),
    ),
    119171: (
        (5, "Dialogi i konsekwencje wyborów sprawiają, że chcę od razu zacząć drugą postać. Towarzysze mają własne cele i naprawdę da się ich polubić."),
        (5, "Turowa walka daje mnóstwo miejsca na eksperymenty. Często wygrywałem dzięki otoczeniu, a nie tylko mocniejszym umiejętnościom."),
        (5, "Gramy we wspólnej drużynie i każda sesja kończy się inną historią. Warto umówić stały termin, bo trudno przerwać po jednej walce."),
        (4, "Świetne rozmowy i rozwój relacji. Na początku liczba zasad trochę przytłaczała, ale spokojniejsze tempo pozwoliło mi się ich nauczyć."),
    ),
    25076: (
        (5, "Arthur i jego relacje z obozem zostali ze mną długo po zakończeniu. To historia, której najlepiej dać czas i nie pomijać rozmów."),
        (4, "Niesamowita dbałość o szczegóły świata. Niektóre czynności są dla mnie zbyt powolne, ale jazda przez otwarte tereny wynagradza ten rytm."),
        (5, "Najbardziej cenię przypadkowe spotkania podczas podróży. Dobrze działa tu spokojna eksploracja zamiast ciągłego gonienia za kolejną misją."),
        (5, "Spędziłam wiele godzin na poznawaniu przyrody i życia obozu. Wolne tempo mi odpowiada, choć trzeba mieć na tę grę dłuższy wieczór."),
    ),
    119133: (
        (4, "Odkrywanie nowych miejsc jest fantastyczne, ale kilka walk wymagało ode mnie sporo cierpliwości. Pomogła zmiana wyposażenia zamiast kolejnych prób tym samym sposobem."),
        (5, "Najlepsze momenty to te, gdy za pozornie zwykłą ścieżką znajduje się cały nowy obszar. Gra bardzo dobrze nagradza ciekawość."),
        (5, "Wspólne wyprawy i pomoc przy bossach dają dużo satysfakcji. Lubię testować różne zestawy broni zamiast trzymać się jednej postaci."),
        (4, "Piękny świat, choć poziom trudności czasem mnie zatrzymywał. Możliwość odejścia w inną stronę sprawia, że łatwiej wrócić do wyzwania później."),
    ),
    1009: (
        (5, "Relacja głównych bohaterów jest poprowadzona bardzo wiarygodnie. Krótkie rozmowy w drodze robią tu równie dużo co najważniejsze sceny."),
        (4, "Dobrze wyważona skradanka i oszczędne zarządzanie zasobami. Konstrukcja etapów jest dość liniowa, ale pasuje do opowiadanej historii."),
        (5, "Napięcie działa nawet wtedy, gdy na ekranie niewiele się dzieje. Warto przeszukiwać otoczenie i czytać pozostawione notatki."),
        (4, "Mocna historia i zapadająca w pamięć muzyka. Nie jest to lekka gra na odpoczynek, ale cieszę się, że poznałam ją do końca."),
    ),
}


def presentation_games():
    queryset = Game.objects.filter(igdb_id__isnull=False).exclude(
        igdb_game_type__in=["DLC", "Expansion"]
    )
    ranked = list(annotate_bayesian_ranking(queryset).order_by(
        F("bayesian_score").desc(nulls_last=True), "title", "pk"
    )[:5])
    popular = list(queryset.order_by(
        F("igdb_rating_count").desc(nulls_last=True), "title", "pk"
    )[:5])
    if len(ranked) < 5:
        raise CommandError("Brakuje pięciu gier IGDB. Uruchom najpierw sync_top_games.")
    return list({game.pk: game for game in [*ranked, *popular]}.values())


class Command(BaseCommand):
    help = "Seed four SpawnPoint reviews per top-five ranked and popular IGDB game."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_reviews działa wyłącznie przy DEBUG=True.")
        users = get_user_model().objects.in_bulk([*REVIEWERS, "michal"], field_name="username")
        if len(users) != len(REVIEWERS) + 1:
            raise CommandError("Brakuje kont demonstracyjnych. Uruchom seed_accounts.")
        games = presentation_games()
        created_count = 0
        for game_index, game in enumerate(games):
            opinions = REVIEW_DATA.get(game.igdb_id, (
                (5, f"Do {game.title} wracam po przerwach i nadal dobrze się bawię. Chętnie porównam wrażenia z innymi graczami SpawnPoint."),
                (4, f"Z {game.title} spędziłem kilka dobrych wieczorów. Nie wszystko przypadło mi do gustu, ale ogólne wrażenie jest pozytywne."),
                (4, f"Po sprawdzeniu {game.title} rozumiem zainteresowanie tą grą. Najlepiej samodzielnie ją poznać, bez nastawiania się na cudze oceny."),
                (3, f"Mam mieszane odczucia po {game.title}. Doceniam pomysł, choć osobiście częściej wybieram inne gry."),
            ))
            for index, (username, (rating, body)) in enumerate(zip(REVIEWERS, opinions)):
                review, created = Review.objects.update_or_create(
                    game=game, user=users[username], defaults={"rating": rating, "body": body},
                )
                Review.objects.filter(pk=review.pk).update(
                    created_at=timezone.now() - timedelta(days=game_index + 1, hours=index * 3)
                )
                created_count += int(created)
            GameFollow.objects.get_or_create(game=game, user=users["michal"])
        self.stdout.write(self.style.SUCCESS(
            f"Recenzje: {len(games)} gier × 4 autorów; nowych: {created_count}. "
            "Michał obserwuje te gry i może dodać własną recenzję."
        ))
