import logging

from django.contrib.auth.models import User
from django.core.signing import TimestampSigner
from django.db import DatabaseError

from site_settings.params import get_param

log = logging.getLogger(__name__)


signer = TimestampSigner()


def population():
    try:
        population = User.objects.filter(is_active=True).count()
        return population
    except DatabaseError:
        log.exception("Could not calculate population.")
        return 0


def required_reputation():
    '''
    Załóżmy, że próg akceptacji wynosi 3.
    W grupie pojawiają się po kolei 1, 2, 3 osoby.
    W takiej sytuacji nikt nie może osiągnąć progu akceptacji wynoszącego 3 bo w grupie są np. 2 osoby.
    Musi więc istnieć mechanizm, który chwilowo obniża próg akceptacji.

    Rozwiązanie:
    populacja - docelowy_próg_akceptacji = chwilowy_próg_akceptacji
    1 - 3 = -2
    2 - 3 = -1
    3 - 3 =  0
    4 - 3 = +1
    5 - 3 = +2
    6 - 3 = +3  # tutaj zaczyna być używany docelowy_próg_akceptacji
    7 - 3 = +3
    8 - 3 = +3

    To rozwiązanie rodzi następny problem:
    Ponieważ próg akceptacji rośnie,
    ale pierwszej osobie w grupie nikt nie dał Akceptuję,
    to po automatycznym podniesieniu progu - pierwsza osoba jest usuwana.

    Stąd bierze się mechanizm automatycznego nadawania istniejącym osobom punktów reputacji:
    grant_automatic_reputation()
    '''
    pop = population()
    acceptance = get_param('acceptance')
    if pop < acceptance * 2:
        return pop - acceptance
    return acceptance
