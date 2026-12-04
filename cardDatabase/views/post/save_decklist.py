from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

import json

from cardDatabase.models import Format, DeckList, Card, TournamentPlayer
from cardDatabase.models.DeckList import UserDeckListZone, DeckListCard, DeckListZone

from cardDatabase.views.utils.deck_tags import clean_deck_tags
from fowsim import constants as CONS


@login_required
@require_POST
def post(request, decklist_id=None):
    data = json.loads(request.body.decode("UTF-8"))
    decklist_data = data["decklist_data"]
    decklist_format = data["deck_format"]
    if "is_public" in data:
        is_public = data["is_public"]
    else:
        is_public = True

    # Check user matches the decklist
    decklist = get_object_or_404(DeckList, pk=decklist_id, profile__user=request.user)

    if decklist.deck_lock == CONS.MODE_TOURNAMENT:
        return HttpResponse("Deck is in tournament mode and cannot be edited!", status=400)

    tournament_player = TournamentPlayer.objects.filter(profile=request.user.profile, deck=decklist).first()

    if tournament_player is not None:
        tournament = tournament_player.tournament
        deck_edit_locked = tournament.deck_edit_locked

        over_edit_deadline = True
        if (
            tournament.deck_edit_deadline is None
            or tournament.deck_edit_deadline.timestamp() > timezone.now().timestamp()
        ):
            over_edit_deadline = False

        if deck_edit_locked or over_edit_deadline:
            return HttpResponse("Deck is in tournament mode and cannot be edited!", status=400)

    #  Clients that know nothing about tags send none, and the deck keeps the ones it has
    tags = clean_deck_tags(data["tags"]) if "tags" in data else None
    if tags is not None and len(tags) > CONS.DECK_TAG_MAX:
        return HttpResponse(f"A deck can have at most {CONS.DECK_TAG_MAX} tags.", status=400)

    decklist.name = decklist_data["name"]
    decklist.comments = decklist_data["comments"]
    decklist.public = is_public
    decklist.deck_format = Format.objects.get(name=decklist_format)
    # reset state if public since public decklists cant have share codes
    if is_public and not tournament_player:
        decklist.shareMode = ""
        decklist.shareCode = ""
    decklist.save()
    if tags is not None:
        decklist.tags.set(tags)
    #  Remove old cards, then rebuild it
    DeckListCard.objects.filter(decklist__pk=decklist.pk).delete()
    UserDeckListZone.objects.filter(decklist__pk=decklist.pk).delete()
    #  The zones arrive in the order the user arranged them in the editor, so the list index
    #  is the position to store.
    for zone_count, zone_data in enumerate(decklist_data["zones"]):
        zone, created = DeckListZone.objects.get_or_create(name=zone_data["name"])
        user_zone = UserDeckListZone.objects.create(zone=zone, position=zone_count, decklist=decklist)
        for card_data in zone_data["cards"]:
            card = Card.objects.get(card_id=card_data["id"])
            try:
                DeckListCard.objects.get_or_create(
                    decklist=decklist,
                    card=card,
                    position=card_data["position"],
                    zone=user_zone,
                    quantity=card_data["quantity"],
                )
            except ValueError:  # Probably user input error somehow, like putting 'e' in the quantity
                pass

    return JsonResponse({"decklist_pk": decklist.pk})
