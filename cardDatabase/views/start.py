from urllib.parse import quote

from django.shortcuts import render
from django.urls import reverse

from cardDatabase.forms import AdvancedSearchForm, SearchForm
from cardDatabase.templatetags.card_database_tags import get_spoiler_url
from cardDatabase.views.utils.search_context import get_search_form_ctx


def get_mobile_links(request):
    links = [
        {"label": "Cards", "url": reverse("cardDatabase-search"), "icon": "fa-magnifying-glass"},
        {"label": "Decks", "url": reverse("cardDatabase-decklist-search"), "icon": "fa-layer-group"},
    ]
    spoiler_url = get_spoiler_url()
    if spoiler_url:
        links.append({"label": "Spoilers", "url": spoiler_url, "icon": "fa-eye"})
    links.append({"label": "Events", "url": reverse("cardDatabase-tournament-list"), "icon": "fa-trophy"})
    if request.user.is_authenticated:
        links.append({"label": "My decks", "url": reverse("cardDatabase-user-decklists"), "icon": "fa-folder-open"})
    else:
        login_url = f"{reverse('login')}?next={quote(request.path)}"
        links.append({"label": "Log in", "url": login_url, "icon": "fa-right-to-bracket"})
    links += [
        {"label": "Packs", "url": reverse("cardDatabase-pack-select"), "icon": "fa-box-open"},
        {"label": "Banlists", "url": reverse("cardDatabase-banlists"), "icon": "fa-ban"},
        {"label": "Metrics", "url": reverse("cardDatabase-metrics"), "icon": "fa-chart-line"},
    ]
    return links


def get(request):
    ctx = get_search_form_ctx()
    ctx["basic_form"] = SearchForm()
    ctx["advanced_form"] = AdvancedSearchForm()
    if request.user_agent.is_mobile or request.user_agent.is_tablet:
        ctx["mobile_links"] = get_mobile_links(request)
    return render(request, "cardDatabase/html/start.html", context=ctx)
