"""
Zone ordering in the deck builder: zones keep the order the user arranged them in, and
never shuffle around because two of them happen to share a position.
"""

import json

import pytest
from django.urls import reverse

from cardDatabase.models import DeckList, Profile
from cardDatabase.models.DeckList import DeckListCard, DeckListZone, UserDeckListZone


def _zone_names_in_order(decklist):
    return list(
        UserDeckListZone.objects.filter(decklist=decklist)
        .order_by("position", "pk")
        .values_list("zone__name", flat=True)
    )


def _save_payload(name, zone_names, format_name, cards_by_zone=None):
    cards_by_zone = cards_by_zone or {}
    return {
        "decklist_data": {
            "name": name,
            "comments": "",
            "zones": [
                {
                    "name": zone_name,
                    "cards": [
                        {"id": card_id, "position": position, "quantity": 1}
                        for position, card_id in enumerate(cards_by_zone.get(zone_name, []), start=1)
                    ],
                }
                for zone_name in zone_names
            ],
        },
        "is_public": True,
        "deck_format": format_name,
    }


@pytest.mark.django_db
class TestUserDeckListZoneDefaultOrdering:
    def test_zones_sharing_a_position_order_by_pk(self, profile, format_obj):
        """Without a tie breaker the database is free to return these in any order."""
        decklist = DeckList.objects.create(profile=profile, name="Tied Deck", deck_format=format_obj)
        created = []
        for name in ["First", "Second", "Third"]:
            zone, _ = DeckListZone.objects.get_or_create(name=name)
            #  The legacy default for DeckListZone.position, so every zone ties
            created.append(UserDeckListZone.objects.create(decklist=decklist, zone=zone, position=99999))

        assert [z.pk for z in UserDeckListZone.objects.filter(decklist=decklist)] == [z.pk for z in created]


@pytest.mark.django_db
class TestCreateDecklistZonePositions:
    def test_default_zones_get_sequential_positions(self, authenticated_client, format_obj, decklist_zones):
        response = authenticated_client.get(reverse("cardDatabase-create-decklist", kwargs={"format": format_obj.name}))
        assert response.status_code == 302

        decklist = DeckList.objects.get(profile__user=authenticated_client.user)
        positions = list(
            UserDeckListZone.objects.filter(decklist=decklist).order_by("position").values_list("position", flat=True)
        )
        assert positions == list(range(len(positions)))
        assert len(positions) == len(decklist_zones)

    def test_zones_do_not_tie_when_the_shared_zone_positions_do(self, authenticated_client, format_obj, formats):
        """Legacy DeckListZone rows all default to position 99999."""
        for name in ["Ruler Area", "Main Deck", "Magic Stone Deck"]:
            zone, _ = DeckListZone.objects.get_or_create(
                name=name, defaults={"show_by_default": True, "position": 99999}
            )
            zone.show_by_default = True
            zone.position = 99999
            zone.save()
            zone.formats.add(format_obj)

        authenticated_client.get(reverse("cardDatabase-create-decklist", kwargs={"format": format_obj.name}))

        decklist = DeckList.objects.get(profile__user=authenticated_client.user)
        positions = list(
            UserDeckListZone.objects.filter(decklist=decklist).order_by("position").values_list("position", flat=True)
        )
        assert positions == [0, 1, 2]


@pytest.mark.django_db
class TestSaveDecklistZoneOrder:
    def test_saved_order_matches_the_order_sent_by_the_editor(self, authenticated_client, format_obj, card):
        user_profile, _ = Profile.objects.get_or_create(user=authenticated_client.user)
        decklist = DeckList.objects.create(profile=user_profile, name="My Deck", deck_format=format_obj)

        order = ["Side Deck", "Ruler Area", "Main Deck", "Magic Stone Deck"]
        response = authenticated_client.post(
            reverse("cardDatabase-save-decklist", kwargs={"decklist_id": decklist.pk}),
            data=json.dumps(_save_payload("My Deck", order, format_obj.name, {"Main Deck": [card.card_id]})),
            content_type="application/json",
        )
        assert response.status_code == 200
        assert _zone_names_in_order(decklist) == order

    def test_a_zone_added_last_can_be_moved_to_the_top_and_stays_there(self, authenticated_client, format_obj, card):
        user_profile, _ = Profile.objects.get_or_create(user=authenticated_client.user)
        decklist = DeckList.objects.create(profile=user_profile, name="My Deck", deck_format=format_obj)
        url = reverse("cardDatabase-save-decklist", kwargs={"decklist_id": decklist.pk})

        #  Saved once with the new zone at the bottom, where "Add New Zone" puts it
        authenticated_client.post(
            url,
            data=json.dumps(_save_payload("My Deck", ["Main Deck", "Side Deck", "New Zone"], format_obj.name)),
            content_type="application/json",
        )
        assert _zone_names_in_order(decklist) == ["Main Deck", "Side Deck", "New Zone"]

        #  Then dragged/moved to the top and saved again
        authenticated_client.post(
            url,
            data=json.dumps(
                _save_payload(
                    "My Deck",
                    ["New Zone", "Main Deck", "Side Deck"],
                    format_obj.name,
                    {"New Zone": [card.card_id]},
                )
            ),
            content_type="application/json",
        )
        assert _zone_names_in_order(decklist) == ["New Zone", "Main Deck", "Side Deck"]

        moved_zone = UserDeckListZone.objects.get(decklist=decklist, zone__name="New Zone")
        assert moved_zone.position == 0
        assert [c.card.card_id for c in moved_zone.cards.all()] == [card.card_id]

    def test_editor_renders_zones_in_the_saved_order(self, authenticated_client, format_obj):
        user_profile, _ = Profile.objects.get_or_create(user=authenticated_client.user)
        decklist = DeckList.objects.create(profile=user_profile, name="My Deck", deck_format=format_obj)

        order = ["Side Deck", "Main Deck", "Ruler Area"]
        authenticated_client.post(
            reverse("cardDatabase-save-decklist", kwargs={"decklist_id": decklist.pk}),
            data=json.dumps(_save_payload("My Deck", order, format_obj.name)),
            content_type="application/json",
        )

        response = authenticated_client.get(reverse("cardDatabase-edit-decklist", kwargs={"decklist_id": decklist.pk}))
        assert response.status_code == 200
        assert [z.zone.name for z in response.context["zones"]] == order


@pytest.mark.django_db
class TestCopyDecklistZoneOrder:
    def test_copy_keeps_zone_order_and_card_placement(self, authenticated_client, format_obj, cards):
        """The source deck's zones all share a position, which used to break the copy."""
        user_profile, _ = Profile.objects.get_or_create(user=authenticated_client.user)
        source = DeckList.objects.create(profile=user_profile, name="Source", deck_format=format_obj)

        source_zones = []
        for name in ["Ruler Area", "Main Deck", "Side Deck"]:
            zone, _ = DeckListZone.objects.get_or_create(name=name)
            source_zones.append(UserDeckListZone.objects.create(decklist=source, zone=zone, position=99999))

        for index, user_zone in enumerate(source_zones):
            DeckListCard.objects.create(decklist=source, card=cards[index], position=1, zone=user_zone, quantity=2)

        response = authenticated_client.get(reverse("cardDatabase-copy-decklist", kwargs={"decklist_id": source.pk}))
        assert response.status_code == 302

        copy = DeckList.objects.filter(profile=user_profile).exclude(pk=source.pk).get()
        assert _zone_names_in_order(copy) == ["Ruler Area", "Main Deck", "Side Deck"]

        copied_zones = UserDeckListZone.objects.filter(decklist=copy).order_by("position")
        assert [z.position for z in copied_zones] == [0, 1, 2]
        #  Each card landed in the copy of the zone it started in
        assert [[c.card.card_id for c in z.cards.all()] for z in copied_zones] == [
            [cards[0].card_id],
            [cards[1].card_id],
            [cards[2].card_id],
        ]
