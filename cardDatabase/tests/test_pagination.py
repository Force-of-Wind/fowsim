from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from cardDatabase.models import Tournament
from fowsim import constants as CONS


@pytest.fixture
def tournaments(format_obj, tournament_level):
    now = timezone.now()
    return [
        Tournament.objects.create(
            title=f"Tournament {i}",
            meta_data={},
            is_online=False,
            registration_deadline=now + timedelta(days=i),
            deck_edit_deadline=now + timedelta(days=i),
            start_datetime=now + timedelta(days=i),
            format=format_obj,
            level=tournament_level,
        )
        for i in range(3)
    ]


@pytest.fixture
def multi_page_views(monkeypatch, cards, races, formats, decklist, decklist_with_cards, tournaments):
    monkeypatch.setattr(CONS, "DECKLIST_PAGE_SIZE", 1)
    username = decklist.profile.user.username
    return [
        (reverse("cardDatabase-search"), {"form_type": "basic-form", "generic_text": "", "num_per_page": 1}, "cards"),
        (
            reverse("cardDatabase-decklist-search"),
            {"form_type": "decklist-form", "contains_card": "", "num_per_page": 1},
            "decklists",
        ),
        (reverse("cardDatabase-view-users-decklist", kwargs={"username": username}), {}, "decklists"),
        (reverse("cardDatabase-tournament-list"), {"num_per_page": 1}, "tournaments"),
    ]


@pytest.mark.django_db
class TestPaginatedViews:
    @pytest.mark.parametrize("page", ["999", "0", "-1"])
    def test_out_of_range_page_shows_last_page(self, client, multi_page_views, page):
        for url, params, context_key in multi_page_views:
            response = client.get(url, params | {"page": page})
            assert response.status_code == 200, url
            page_obj = response.context[context_key]
            assert page_obj.paginator.num_pages > 1, url
            assert page_obj.number == page_obj.paginator.num_pages, url

    @pytest.mark.parametrize("page", ["abc", "", "1.5"])
    def test_non_integer_page_shows_first_page(self, client, multi_page_views, page):
        for url, params, context_key in multi_page_views:
            response = client.get(url, params | {"page": page})
            assert response.status_code == 200, url
            assert response.context[context_key].number == 1, url

    def test_valid_page_is_shown(self, client, multi_page_views):
        for url, params, context_key in multi_page_views:
            response = client.get(url, params | {"page": 2})
            assert response.status_code == 200, url
            assert response.context[context_key].number == 2, url
            assert 2 in response.context["page_range"], url

    @pytest.mark.parametrize("num_per_page", ["abc", "0", "-5", ""])
    def test_bad_page_size_uses_default(self, client, multi_page_views, num_per_page):
        for url, params, context_key in multi_page_views:
            if "num_per_page" not in params:
                continue
            response = client.get(url, params | {"num_per_page": num_per_page})
            assert response.status_code == 200, url
            assert response.context[context_key].paginator.per_page == 30, url
