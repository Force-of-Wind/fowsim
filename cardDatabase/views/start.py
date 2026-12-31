from urllib.parse import quote

from django.shortcuts import render
from django.urls import reverse

from cardDatabase.forms import AdvancedSearchForm, SearchForm
from cardDatabase.models.CardType import Card
from cardDatabase.models.Spoilers import SpoilerSeason
from cardDatabase.views.utils.search_context import full_set_code_to_name, get_search_form_ctx, get_set_query

FAN_POSITIONS = {1: [(0, "solo")], 2: [(1, "back"), (0, "front")], 3: [(1, "left"), (2, "right"), (0, "centre")]}


def get_spoiler_spotlight():
    spoiler_sets = list(SpoilerSeason.objects.filter(is_active=True).values_list("set_code", flat=True))
    if not spoiler_sets:
        return None
    cards = list(
        Card.objects.filter(get_set_query(spoiler_sets))
        .exclude(_card_image="")
        .exclude(_card_image=None)
        .order_by("-pk")[:3]
    )
    return {
        "title": ", ".join(full_set_code_to_name(code) or code for code in spoiler_sets),
        "url": f"{reverse('cardDatabase-search')}?spoiler_season={','.join(spoiler_sets)}",
        "fan": [(cards[index], position) for index, position in FAN_POSITIONS.get(len(cards), [])],
    }


def menu_link(label, url, icon):
    return {"label": label, "url": url, "icon": icon}


def get_menu_groups(request):
    if request.user.is_authenticated:
        account = menu_link("My decklists", reverse("cardDatabase-user-decklists"), "fa-folder-open")
    else:
        account = menu_link("Log in", f"{reverse('login')}?next={quote(request.path)}", "fa-right-to-bracket")
    return [
        (
            "Search",
            [
                menu_link("Card database", reverse("cardDatabase-search"), "fa-sliders"),
                menu_link("Deck search", reverse("cardDatabase-decklist-search"), "fa-layer-group"),
            ],
        ),
        ("Your decks", [account]),
        (
            "Play",
            [
                menu_link("Tournaments", reverse("cardDatabase-tournament-list"), "fa-trophy"),
                menu_link("Pack simulator", reverse("cardDatabase-pack-select"), "fa-box-open"),
            ],
        ),
        (
            "Reference",
            [
                menu_link("Banlists", reverse("cardDatabase-banlists"), "fa-ban"),
                menu_link("Metrics", reverse("cardDatabase-metrics"), "fa-chart-line"),
            ],
        ),
    ]


def get(request):
    ctx = get_search_form_ctx()
    ctx["basic_form"] = SearchForm()
    ctx["advanced_form"] = AdvancedSearchForm()
    if request.user_agent.is_mobile or request.user_agent.is_tablet:
        ctx["mobile_landing"] = True
        ctx["spoiler_spotlight"] = get_spoiler_spotlight()
        ctx["menu_groups"] = get_menu_groups(request)
    return render(request, "cardDatabase/html/start.html", context=ctx)
