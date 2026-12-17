from pathlib import Path

import pytest

from three_statement.history import load_case
from three_statement.models import Case

SAMPLE = Path("cases/sample_sme_history.yaml")


@pytest.fixture
def case() -> Case:
    return load_case(SAMPLE)
