"""
Tests for the production LOGGING config: server errors must reach stdout/stderr (so they show up in `heroku logs`)
without breaking the ADMINS error emails, and without adding noise in development.
"""

import logging.config
from contextlib import contextmanager

import pytest
from django.conf import settings as django_settings
from django.http import Http404
from django.test import Client
from django.urls import path

from fowsim import settings as base_settings


def raise_error(request):
    raise RuntimeError("boom from test_logging")


def raise_not_found(request):
    raise Http404()


urlpatterns = [
    path("boom/", raise_error),
    path("missing/", raise_not_found),
]


@contextmanager
def production_logging():
    """Apply the real LOGGING config (test_settings disables logging), restoring the test config afterwards.

    Used inside the test body rather than as a fixture: the console handler binds to whatever sys.stderr is when it is
    created, and capsys swaps that stream between fixture setup and the test call.
    """
    logging.config.dictConfig(base_settings.LOGGING)
    try:
        yield
    finally:
        logging.config.dictConfig(django_settings.LOGGING)


@pytest.mark.django_db
@pytest.mark.urls("cardDatabase.tests.test_logging")
class TestProductionLogging:
    def test_server_error_traceback_is_printed_and_emailed(self, settings, capsys, mailoutbox):
        settings.DEBUG = False
        settings.ADMINS = [("Admin", "admin@example.com")]

        with production_logging():
            response = Client(raise_request_exception=False).get("/boom/")

        assert response.status_code == 500
        err = capsys.readouterr().err
        assert "ERROR django.request: Internal Server Error: /boom/" in err
        assert "RuntimeError: boom from test_logging" in err
        assert len(mailoutbox) == 1

    def test_not_found_is_not_printed(self, settings, capsys):
        settings.DEBUG = False

        with production_logging():
            response = Client().get("/missing/")

        assert response.status_code == 404
        assert "django.request" not in capsys.readouterr().err

    def test_nothing_extra_is_printed_in_debug(self, settings, capsys):
        settings.DEBUG = True

        with production_logging():
            response = Client(raise_request_exception=False).get("/boom/")

        assert response.status_code == 500
        assert "ERROR django.request" not in capsys.readouterr().err
