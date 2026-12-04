from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.urls import reverse

from cardDatabase.models import DeckList, DeckListCard
from cardDatabase.models.DeckList import UserDeckListZone


@login_required
def get(request, decklist_id=None):
    try:
        original_decklist = DeckList.objects.get(pk=decklist_id)
    except DeckList.DoesNotExist:
        return HttpResponseRedirect(reverse("cardDatabase-user-decklists"))

    new_decklist = DeckList.objects.create(
        profile=request.user.profile, name=original_decklist.name, comments=original_decklist.comments
    )
    new_decklist.tags.set(original_decklist.tags.all())
    cards = DeckListCard.objects.filter(decklist__pk=original_decklist.pk).select_related("zone")
    original_zones = UserDeckListZone.objects.filter(decklist__pk=original_decklist.pk).order_by("position", "pk")

    #  Map the original zone to its copy by pk; looking the copy up by (position, zone) breaks
    #  when the original deck has two zones sharing a position or a name.
    zone_copies = {}
    for position, zone in enumerate(original_zones):
        zone_copies[zone.pk] = UserDeckListZone.objects.create(decklist=new_decklist, position=position, zone=zone.zone)

    for card in cards:
        zone = zone_copies.get(card.zone_id)
        if zone is None:
            continue
        DeckListCard.objects.create(
            decklist=new_decklist, card=card.card, position=card.position, zone=zone, quantity=card.quantity
        )

    if request.user_agent.is_mobile or request.user_agent.is_tablet:
        return HttpResponseRedirect(
            reverse("cardDatabase-edit-decklist-mobile", kwargs={"decklist_id": new_decklist.pk})
        )
    else:
        return HttpResponseRedirect(reverse("cardDatabase-edit-decklist", kwargs={"decklist_id": new_decklist.pk}))
