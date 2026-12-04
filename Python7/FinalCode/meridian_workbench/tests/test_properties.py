"""Property-based checks: Hypothesis writes the inputs, and we state what must always be true."""

from hypothesis import given, settings
from hypothesis import strategies as st

from meridian_workbench.domain import OrderStatus
from meridian_workbench.parsing import parse_status

SPACE = st.text(alphabet=" \t\n", max_size=5)  # the whitespace parse_status promises to ignore


@settings(max_examples=100, deadline=None)
@given(status=st.sampled_from(list(OrderStatus)), left=SPACE, right=SPACE)
def test_normalising_a_normalised_status_changes_nothing(
    status: OrderStatus, left: str, right: str
) -> None:
    once = parse_status(left + status.value + right)
    twice = parse_status(once.value)
    assert once is status
    assert twice is once
