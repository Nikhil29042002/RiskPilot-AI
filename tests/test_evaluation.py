import pytest

from evaluation.__main__ import cases, evaluate_case


@pytest.mark.parametrize("case", cases(), ids=lambda case: case["id"])
def test_numerical_evaluation(case):
    _, result = evaluate_case(case)
    assert result["passed"], result
