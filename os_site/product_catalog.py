"""Catálogo padrão de peças para as ordens de serviço DSTAK.

Módulo isolado: não altera pedidos existentes nem a interface até ser integrado.
"""
from copy import deepcopy

ADULT_SIZES = ("P", "M", "G", "GG", "XG", "XGG")
CHILD_SIZES = tuple(str(n) for n in range(2, 17, 2))
NUMBERED_SIZES = tuple(str(n) for n in range(34, 61, 2))

DEFAULT_CATEGORIES = {
    "Camisas": {
        "products": ("Camisa",),
        "size_groups": {
            "Adulto": ADULT_SIZES,
            "Infantil": CHILD_SIZES,
            "Babylook": ADULT_SIZES,
        },
    },
    "Shorts e bermudas": {
        "products": ("Short", "Bermuda"),
        "size_groups": {"Letras": ADULT_SIZES, "Numeração": NUMBERED_SIZES},
    },
    "Calças": {
        "products": ("Calça",),
        "size_groups": {"Numeração": NUMBERED_SIZES},
    },
    "Blusas": {
        "products": ("Blusa",),
        "size_groups": {"Adulto": ADULT_SIZES},
    },
    "Outros produtos": {"products": (), "size_groups": {}},
}


def default_catalog():
    """Devolve uma cópia independente para permitir personalização por loja."""
    return deepcopy(DEFAULT_CATEGORIES)


def valid_size(category, group, size, catalog=None):
    """Confere um tamanho sem assumir que toda peça usa a grade de camisas."""
    categories = catalog if catalog is not None else DEFAULT_CATEGORIES
    groups = categories.get(category, {}).get("size_groups", {})
    return str(size) in groups.get(group, ())


def category_for_product(product, catalog=None):
    """Encontra a categoria da peça cadastrada, sem alterar pedidos antigos."""
    categories = catalog if catalog is not None else DEFAULT_CATEGORIES
    for category, details in categories.items():
        if product in details.get("products", ()):
            return category
    return None


def size_groups_for_product(product, catalog=None):
    """Retorna apenas as grades pertinentes à peça escolhida."""
    categories = catalog if catalog is not None else DEFAULT_CATEGORIES
    category = category_for_product(product, categories)
    if category is None:
        return {}
    return deepcopy(categories[category].get("size_groups", {}))
