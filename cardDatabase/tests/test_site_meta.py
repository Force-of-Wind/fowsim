import pytest
from django.urls import reverse

from cardDatabase.models.CardType import Card
from cardDatabase.models.Spoilers import SpoilerSeason
from fowsim import constants as CONS

IPHONE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)


def get_home(client, mobile=False):
    extra = {"HTTP_USER_AGENT": IPHONE_UA} if mobile else {}
    return client.get(reverse("cardDatabase-home"), **extra).content.decode()


@pytest.mark.django_db
class TestHeadMetadata:
    def test_home_has_preview_and_icon_tags(self, client):
        content = get_home(client)
        assert f'content="{CONS.SITE_PREVIEW_IMAGE_URL}"' in content
        assert 'name="twitter:card" content="summary_large_image"' in content
        assert f'href="{reverse("cardDatabase-web-manifest")}"' in content
        assert 'rel="apple-touch-icon"' in content
        assert f'name="theme-color" content="{CONS.BRAND_NIGHT}"' in content

    def test_card_page_keeps_thumbnail_preview(self, client, card):
        content = client.get(reverse("cardDatabase-view-card", args=[card.card_id])).content.decode()
        assert 'name="twitter:card" content="summary"' in content


@pytest.mark.django_db
class TestHeader:
    def test_desktop_header_keeps_title_in_banner(self, client):
        content = get_home(client)
        assert '<header id="header">' in content
        assert '<main id="base-body">' in content
        assert 'id="site-title"' in content
        assert 'aria-label="Force of Wind"' in content
        assert 'id="social-media"' not in content
        assert 'class="landing-title"' not in content

    def test_mobile_title_only_on_home_page(self, client):
        assert '<h1 class="landing-title">Force of Wind</h1>' in get_home(client, mobile=True)
        inner = client.get(reverse("cardDatabase-tournament-list"), HTTP_USER_AGENT=IPHONE_UA).content.decode()
        assert "landing-title" not in inner
        assert 'id="social-media"' not in inner


@pytest.mark.django_db
class TestFooter:
    @pytest.mark.parametrize("url_name", ["cardDatabase-home", "cardDatabase-tournament-list"])
    def test_footer_has_community_links(self, client, url_name):
        content = client.get(reverse(url_name)).content.decode()
        assert 'id="site-footer"' in content
        assert "discord.com/invite/8S5XW6pUEF" in content
        assert "discord.com/invite/0xN4Mgo37JyrCEc1" in content
        assert "fowtcg.com" in content
        assert "Force of Wind Tools" not in content


def add_card_with_image(card_id):
    card = Card.objects.create(
        name=card_id, name_without_punctuation=card_id, card_id=card_id, cost="{1}", rarity="R", ATK=0, DEF=0
    )
    Card.objects.filter(pk=card.pk).update(_card_image=f"cards/{card_id}.jpg")
    return card


@pytest.mark.django_db
class TestMobileLanding:
    def test_mobile_shows_search_and_grouped_menu(self, client):
        content = get_home(client, mobile=True)
        assert 'class="landing-search"' in content
        assert 'placeholder="Search cards by name or text"' in content
        assert 'class="menu-grouped"' in content
        for title in ["Search", "Your decks", "Play", "Reference"]:
            assert f'<h2 class="landing-section-title">{title}</h2>' in content
        assert f'href="{reverse("login")}?next=/"' in content
        assert "landing-panels" not in content

    def test_desktop_keeps_panels(self, client):
        content = get_home(client)
        assert "landing-panels" in content
        assert "menu-grouped" not in content

    def test_logged_in_user_gets_decklists_link(self, authenticated_client):
        content = get_home(authenticated_client, mobile=True)
        assert f'href="{reverse("cardDatabase-user-decklists")}"' in content
        assert f'href="{reverse("login")}?next=/"' not in content

    def test_spotlight_hidden_without_an_active_spoiler_season(self, client):
        add_card_with_image("TST-001")
        assert 'class="spotlight"' not in get_home(client, mobile=True)
        SpoilerSeason.objects.create(set_code="TST", is_active=False)
        assert 'class="spotlight"' not in get_home(client, mobile=True)

    def test_spotlight_fans_the_newest_spoiler_cards(self, client):
        for card_id in ["TST-001", "TST-002", "TST-003", "TST-004"]:
            add_card_with_image(card_id)
        add_card_with_image("OLD-001")
        SpoilerSeason.objects.create(set_code="TST", is_active=True)
        content = get_home(client, mobile=True)
        assert 'class="spotlight" href="/search/?spoiler_season=TST"' in content
        assert "TST-001.jpg" not in content
        assert "OLD-001.jpg" not in content
        order = [content.index(f"{card_id}.jpg") for card_id in ["TST-003", "TST-002", "TST-004"]]
        assert order == sorted(order)
        assert content.index('spotlight-centre" src="') < content.index("TST-004.jpg")

    def test_spotlight_with_a_single_card(self, client):
        add_card_with_image("TST-001")
        SpoilerSeason.objects.create(set_code="TST", is_active=True)
        content = get_home(client, mobile=True)
        assert 'spotlight-solo" src="' in content
        assert content.count("spotlight-card ") == 1


@pytest.mark.django_db
class TestSiteMetaViews:
    def test_web_manifest(self, client):
        response = client.get(reverse("cardDatabase-web-manifest"))
        assert response.status_code == 200
        assert response["Content-Type"] == "application/manifest+json"
        manifest = response.json()
        assert manifest["name"] == "Force of Wind"
        assert manifest["theme_color"] == CONS.BRAND_NIGHT
        assert {icon["sizes"] for icon in manifest["icons"]} == {"192x192", "512x512"}
        assert any(icon.get("purpose") == "maskable" for icon in manifest["icons"])

    def test_favicon_redirects_to_static_icon(self, client):
        response = client.get("/favicon.ico")
        assert response.status_code == 302
        assert response["Location"].endswith("img/brand/favicon.ico")
