import pytest
from django.urls import reverse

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
    def test_desktop_header(self, client):
        content = get_home(client)
        assert '<header id="header">' in content
        assert '<main id="base-body">' in content
        assert 'aria-label="Force of Wind"' in content
        assert "header-title-strip" not in content
        assert 'id="social-media"' not in content

    def test_mobile_header_puts_title_below_banner(self, client):
        content = get_home(client, mobile=True)
        assert "header-title-strip" in content
        assert 'id="social-media"' not in content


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


@pytest.mark.django_db
class TestMobileLanding:
    def test_mobile_shows_search_and_tiles(self, client):
        content = get_home(client, mobile=True)
        assert 'class="landing-search"' in content
        assert 'placeholder="Search cards by name or text"' in content
        assert 'class="landing-tiles"' in content
        assert "landing-panels" not in content
        assert f'href="{reverse("login")}?next=/"' in content

    def test_desktop_keeps_panels(self, client):
        content = get_home(client)
        assert "landing-panels" in content
        assert "landing-tiles" not in content

    def test_spoiler_tile_only_when_a_season_is_active(self, client):
        assert "spoiler_season=" not in get_home(client, mobile=True)
        SpoilerSeason.objects.create(set_code="NEV", is_active=True)
        assert "spoiler_season=NEV" in get_home(client, mobile=True)

    def test_logged_in_user_gets_decklists_tile(self, authenticated_client):
        content = get_home(authenticated_client, mobile=True)
        assert f'href="{reverse("cardDatabase-user-decklists")}"' in content
        assert f'href="{reverse("login")}?next=/"' not in content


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
