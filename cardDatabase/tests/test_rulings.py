import pytest
from django.utils import timezone

from cardDatabase.models.CardType import Tag
from cardDatabase.models.Rulings import Restriction, Ruling


@pytest.mark.django_db
class TestLastModifiedIsTimezoneAware:
    def test_ruling_resave(self, card):
        ruling = Ruling.objects.create(card=card, text="Original ruling")
        ruling.text = "Updated ruling"
        ruling.save()

        assert timezone.is_aware(ruling.last_modified)

    def test_restriction_resave(self):
        restriction = Restriction.objects.create(tag=Tag.objects.create(name="Tag"), text="Original restriction")
        restriction.text = "Updated restriction"
        restriction.save()

        assert timezone.is_aware(restriction.last_modified)
