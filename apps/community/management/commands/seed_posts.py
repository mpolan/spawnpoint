from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.community.models import Comment, Post, PostReaction, Tag
from apps.games.models import Game


AUTHORS = ("michal", "anna", "kuba", "ola", "kasia", "piotr", "natalia", "bartek")
SEED_TAG = "demo-community"
TOPICS = (
    (1942, "Wiedźmin 3", "zlecenia wiedźmińskie", "ukończenie kontraktu bez otrzymania obrażeń", ("RPG", "Eksploracja")),
    (119133, "Elden Ring", "dobór broni i nauka uników", "pokonanie trudnego bossa po wielu próbach", ("RPG", "Wyzwania")),
    (72, "Portal 2", "wspólne rozwiązywanie zagadek", "ukończenie kampanii kooperacyjnej", ("Kooperacja", "Zagadki")),
    (121, "Minecraft", "budowa wspólnej bazy", "ukończenie pierwszej dużej budowli w survivalu", ("Kooperacja", "Budowanie")),
    (None, "Wieczory ze SpawnPoint", "organizacja regularnych sesji", "pierwszy miesiąc regularnych spotkań ze znajomymi", ("Społeczność", "Organizacja")),
)
PATTERNS = (
    (Post.PostType.DISCUSSION, "{name}: co sprawia Wam najwięcej frajdy?",
     "Ostatnio wracam do tematu: {focus}. Najbardziej cenię momenty, kiedy mogę spokojnie poeksperymentować zamiast od razu szukać gotowego rozwiązania.\n\nJak Wy do tego podchodzicie? Wolicie odkrywać wszystko samodzielnie czy porównywać pomysły z innymi graczami?",
     "Po kilku dniach rozmów zmieniłem podejście. Zostawiam sobie pierwszą próbę bez podpowiedzi, a dopiero później zaglądam do wskazówek. Chętnie przeczytam kolejne opinie."),
    (Post.PostType.QUESTION, "{name}: od czego najlepiej zacząć?",
     "Potrzebuję wskazówek w temacie: {focus}. Mam zwykle godzinę wieczorem i chciałbym wykorzystać ją sensownie.\n\nCo warto przygotować przed rozpoczęciem? Zależy mi na odpowiedziach bez spoilerów i bez zakładania dużego doświadczenia.",
     "Sprawdziłem część propozycji z poprzedniego wpisu. Teraz szukam bardziej szczegółowych wskazówek: jakie błędy najczęściej popełniają początkujący?"),
    (Post.PostType.GUIDE, "{name}: kilka wskazówek na spokojny start",
     "Temat poradnika: {focus}. To moje notatki po kilku sesjach, a nie jedyny właściwy sposób grania.\n\n1. Ustal mały cel na jedną sesję. Łatwiej zauważyć postęp, kiedy nie próbujesz zrobić wszystkiego naraz.\n\n2. Zapisuj, co się sprawdziło. Po przerwie krótka notatka pozwala wrócić do zabawy bez ponownego sprawdzania wszystkich ustawień.\n\n3. Testuj jedną zmianę naraz. Jeśli jednocześnie zmienisz kilka rzeczy, trudno ocenić, która faktycznie pomogła.\n\n4. Rób przerwy. Po kilku nieudanych próbach często lepiej odejść na chwilę, niż powtarzać ten sam błąd.\n\n5. Pytaj o konkrety. Opisz, co już sprawdziłeś i gdzie pojawia się problem. Innym graczom łatwiej wtedy podać przydatną wskazówkę.\n\nPodzielcie się własnymi sposobami w komentarzach. Zbiorę powtarzające się uwagi do następnej wersji poradnika.",
     "Uzupełnienie: przed kolejną sesją warto wrócić do ostatniej notatki i wybrać jeden element do poprawienia. Nie trzeba realizować całego planu podczas jednego wieczoru."),
    (Post.PostType.ACHIEVEMENT, "{name}: mały sukces po długich próbach",
     "Wreszcie się udało: {achievement}! Nie jest to żaden rekord, ale dla mnie to spory postęp.\n\nNajwięcej pomogło rozłożenie zadania na mniejsze kroki i spokojne przeanalizowanie poprzednich prób. Dzięki osobom, które podpowiadały i motywowały do dalszej gry.",
     "Kolejna próba była już znacznie spokojniejsza. Tym razem udało się powtórzyć wynik bez korzystania z poprzednich notatek. Jakie własne małe sukcesy ostatnio świętowaliście?"),
    (Post.PostType.LFG, "{name}: szukamy ekipy na wieczór",
     "Szukamy 2–3 osób do wspólnej sesji. Plan na wieczór: {focus}.\n\nTermin: piątek, około 19:30–21:30. Komunikacja głosowa mile widziana, ale nieobowiązkowa. Gramy spokojnie, bez presji na wynik. Nowe osoby są tak samo mile widziane jak doświadczeni gracze.\n\nNapisz w komentarzu, w jakich godzinach możesz dołączyć i czy potrzebujesz pomocy na starcie.",
     "Organizujemy kolejną sesję w sobotę po 20:00. Tym razem zaczniemy od krótkiego omówienia planu i podziału zadań. Dajcie znać, czy odpowiada Wam taki termin."),
)
COMMENT_BODIES = (
    "Dzięki za wpis! Mogę dołączyć w piątek po 19:30. Daj znać, czy termin nadal aktualny.",
    "U mnie sprawdziło się spokojniejsze tempo i krótsze sesje. Chętnie porównam doświadczenia.",
    "Mam trochę inne podejście, ale dobrze poznać drugą perspektywę.\nMożemy rozwinąć temat podczas wspólnego spotkania.",
)


class Command(BaseCommand):
    help = (
        "Create 50 demo community posts (40 published, 10 drafts), tags, comments and reactions. "
        "Requires seed_accounts and existing IGDB games. Reruns restore matching demo posts."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_posts działa wyłącznie przy DEBUG=True.")
        users = get_user_model().objects.in_bulk(AUTHORS, field_name="username")
        missing_users = set(AUTHORS) - set(users)
        if missing_users:
            raise CommandError("Uruchom seed_accounts. Brakuje kont: " + ", ".join(sorted(missing_users)))
        required_games = {topic[0] for topic in TOPICS if topic[0] is not None}
        games = Game.objects.in_bulk(required_games, field_name="igdb_id")
        if set(games) != required_games:
            raise CommandError("Brakuje gier IGDB. Uruchom sync_top_games przed seed_posts.")

        marker, _ = Tag.objects.get_or_create(
            name__iexact="Demo Community", defaults={"name": "Demo Community", "slug": SEED_TAG},
        )
        # Serialize concurrent seed runs using the shared marker tag.
        Tag.objects.select_for_update().get(pk=marker.pk)
        created_count = 0
        comment_count = 0
        created_comments = 0
        now = timezone.now()
        for topic_index, (igdb_id, name, focus, achievement, tag_names) in enumerate(TOPICS):
            tags = [marker]
            for tag_name in tag_names:
                tag, _ = Tag.objects.get_or_create(
                    name__iexact=tag_name,
                    defaults={"name": tag_name, "slug": slugify(tag_name)},
                )
                tags.append(tag)
            values = {"name": name, "focus": focus, "achievement": achievement}
            for type_index, (post_type, title_template, body_template, followup) in enumerate(PATTERNS):
                for variant in range(2):
                    index = topic_index * 10 + type_index * 2 + variant
                    draft = variant == 1 and topic_index >= 3
                    title = title_template.format(**values) + (" — część 2" if variant else "")
                    body = body_template.format(**values)
                    if variant:
                        body += "\n\n" + followup
                    post = Post.objects.filter(tags=marker, title=title).first()
                    is_new = post is None
                    if is_new:
                        post = Post(title=title)
                    if index == 0:
                        post.author = None
                    elif draft:
                        post.author = users["michal"]
                    else:
                        post.author = users[AUTHORS[index % len(AUTHORS)]]
                    post.game = games.get(igdb_id)
                    post.body = body
                    post.post_type = post_type
                    post.status = Post.StatusType.DRAFT if draft else Post.StatusType.PUBLISHED
                    post.edited_at = None
                    post.full_clean(exclude=["author"] if post.author is None else None)
                    post.save()
                    created_at = now - timedelta(hours=index * 7 + 1)
                    Post.objects.filter(pk=post.pk).update(created_at=created_at, updated_at=created_at)
                    post.tags.set(tags)
                    created_count += int(is_new)

                    if draft:
                        continue
                    for comment_index in range(index % 4):
                        commenter = users[AUTHORS[(index + comment_index + 1) % len(AUTHORS)]]
                        comment, created = Comment.objects.get_or_create(
                            post=post, author=commenter, body=COMMENT_BODIES[comment_index],
                        )
                        comment_date = created_at + timedelta(minutes=10 * (comment_index + 1))
                        Comment.objects.filter(pk=comment.pk).update(
                            created_at=comment_date, updated_at=comment_date, edited_at=None,
                        )
                        comment_count += 1
                        created_comments += int(created)
                    for reaction_index in range(index % 6):
                        reactor = users[AUTHORS[(index + reaction_index + 1) % len(AUTHORS)]]
                        PostReaction.objects.update_or_create(
                            post=post, user=reactor,
                            defaults={"reaction_type": PostReaction.ReactionType.DISLIKE
                                      if reaction_index == 4 else PostReaction.ReactionType.LIKE},
                        )
        self.stdout.write(self.style.SUCCESS(
            f"Posty demo: 50 (nowych: {created_count}), opublikowane: 40, szkice: 10. "
            f"Komentarze demo: {comment_count} (nowych: {created_comments}). "
            "Ponowne uruchomienie przywraca treść i status wpisów demo oraz daty wpisów i komentarzy."
        ))
