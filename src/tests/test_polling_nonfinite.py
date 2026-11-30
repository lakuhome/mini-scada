import math

import pytest

from src.da.polling_engine import PollingEngine


@pytest.mark.parametrize("parameter", ["timeout", "retry_interval"])
@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_nonfinite_timing_rejected_before_polling(parameter, value):
    with pytest.raises(ValueError):
        PollingEngine(**{parameter: value})
