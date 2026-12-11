import pytest
from django.core.management import call_command


@pytest.mark.unit
def test_run_etl_solo_advierte():
    call_command("run_etl")
