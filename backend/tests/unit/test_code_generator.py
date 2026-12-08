import re

import pytest

from app.services.code_generator import (
    CODE_ALPHABET,
    CODE_LENGTH,
    generate_business_code,
    slugify,
)


def test_codes_have_the_right_length_and_alphabet():
    for _ in range(200):
        code = generate_business_code()
        assert len(code) == CODE_LENGTH
        assert set(code) <= set(CODE_ALPHABET)


def test_alphabet_has_no_confusable_characters():
    assert not set("0O1ILi") & set(CODE_ALPHABET)


def test_codes_are_not_repeated_in_a_big_sample():
    assert len({generate_business_code() for _ in range(2000)}) > 1990


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Barbería Ñandú #1", "barberia-nandu-1"),
        ("  Clínica   San José  ", "clinica-san-jose"),
        ("Tienda_de_Ropa", "tienda-de-ropa"),
        ("!!!", "local"),
        ("日本語", "local"),
    ],
)
def test_slugify(text, expected):
    assert slugify(text) == expected


def test_slugify_output_is_always_url_safe_and_short():
    slug = slugify("á" * 500 + " x " * 100)
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug)
    assert len(slug) <= 100