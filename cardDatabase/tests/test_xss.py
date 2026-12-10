"""
Regression tests for stored XSS via user-controlled deck data (e.g. deck zone names) that is embedded in
<script> blocks on the public decklist page.
"""

import json

import pytest
from django.urls import reverse

from cardDatabase.models import DeckList
from cardDatabase.models.DeckList import DeckListCard, DeckListZone, UserDeckListZone
from cardDatabase.templatetags.card_database_tags import dict_to_json, json_for_script

PAYLOAD = "</script><script>alert('xss')</script>"


class TestJsonForScript:
    def test_escapes_script_breaking_characters(self):
        output = json_for_script({"zone": PAYLOAD})
        for char in ("<", ">", "&", "'"):
            assert char not in output

    def test_round_trips_to_original_value(self):
        data = [{"zone": PAYLOAD, "name": "Tom & Jerry's <Deck>"}]
        assert json.loads(json_for_script(data)) == data

    def test_dict_to_json_is_escaped(self):
        assert "</script>" not in dict_to_json([{"zone": PAYLOAD}])


@pytest.mark.django_db
class TestDecklistZoneNameXss:
    @pytest.fixture
    def malicious_deck(self, profile, format_obj, card):
        deck = DeckList.objects.create(profile=profile, name="Evil Deck", public=True, deck_format=format_obj)
        zone = DeckListZone.objects.create(name=PAYLOAD)
        user_zone = UserDeckListZone.objects.create(decklist=deck, zone=zone, position=1)
        DeckListCard.objects.create(decklist=deck, card=card, position=1, zone=user_zone, quantity=1)
        return deck

    def test_zone_name_cannot_break_out_of_script(self, client, malicious_deck):
        url = reverse("cardDatabase-view-decklist", kwargs={"decklist_id": malicious_deck.pk})
        response = client.get(url)

        assert response.status_code == 200
        assert PAYLOAD not in response.content.decode()
