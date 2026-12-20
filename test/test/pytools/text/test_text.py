import logging

import pytest

from pytools.text import CharacterMatrix, camel_case_to_snake_case, format_table

log = logging.getLogger(__name__)


def test_string_conversion() -> None:
    camel_snake_conversions = [
        ("", ""),
        ("RandomForestDF", "random_forest_df"),
        ("!@#$%", "!@#$%"),
        ("HTTPRequest", "http_request"),
        ("MyHTTPRequest", "my_http_request"),
        ("My_HTTP_Request", "my_http_request"),
        ("My__HTTP__Request", "my__http__request"),
        ("My_HT_TP_Request", "my_ht_tp_request"),
        ("My___HT___TP___Request", "my___ht___tp___request"),
        ("MyHTTPRequest123", "my_http_request123"),
        ("MyHT123TPRequest123", "my_ht_123_tp_request123"),
        ("MyHT$!3&TPRequest$^&7&", "my_ht_$!_3_&_tp_request_$^&_7_&"),
    ]

    for camel, snake in camel_snake_conversions:
        assert camel_case_to_snake_case(camel) == snake


def test_character_matrix_invalid_size() -> None:
    with pytest.raises(ValueError, match="arg n_columns must be positive"):
        CharacterMatrix(n_rows=1, n_columns=0)
    with pytest.raises(ValueError, match="arg n_rows must be positive"):
        CharacterMatrix(n_rows=0, n_columns=1)


def test_format_table_alignment() -> None:
    assert format_table(headings=["a", "bbb"], data=[[1, 2]], alignment=["<", "^"]) == (
        "a  bbb\n=  ===\n1   2 \n"
    )
    with pytest.raises(ValueError, match="alignment options"):
        format_table(headings=["a"], data=[[1]], alignment=["="])
