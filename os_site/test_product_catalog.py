"""Testes do catálogo de peças DSTAK; execute: python -m unittest discover -s os_site -p 'test_product_catalog.py'"""
import unittest
from product_catalog import (
    ADULT_SIZES, CHILD_SIZES, NUMBERED_SIZES, default_catalog, valid_size,
)


class ProductCatalogTests(unittest.TestCase):
    def test_calca_uses_numbered_sizes_34_to_60(self):
        self.assertEqual(NUMBERED_SIZES, tuple(str(n) for n in range(34, 61, 2)))
        self.assertTrue(valid_size("Calças", "Numeração", "34"))
        self.assertTrue(valid_size("Calças", "Numeração", "60"))
        self.assertFalse(valid_size("Calças", "Numeração", "P"))

    def test_shorts_support_both_size_grids(self):
        self.assertTrue(valid_size("Shorts e bermudas", "Letras", "GG"))
        self.assertTrue(valid_size("Shorts e bermudas", "Numeração", "42"))

    def test_shirts_separate_adult_child_and_babylook(self):
        catalog = default_catalog()
        self.assertEqual(catalog["Camisas"]["size_groups"]["Infantil"], CHILD_SIZES)
        self.assertEqual(catalog["Camisas"]["size_groups"]["Babylook"], ADULT_SIZES)
        self.assertFalse(valid_size("Camisas", "Infantil", "GG"))

    def test_product_lookup(self):
        from product_catalog import category_for_product, size_groups_for_product
        self.assertEqual(category_for_product("Calça"), "Calças")
        self.assertEqual(size_groups_for_product("Calça")["Numeração"][0], "34")
        self.assertEqual(size_groups_for_product("Calça")["Numeração"][-1], "60")
        self.assertEqual(size_groups_for_product("Short")["Letras"][0], "P")
        self.assertEqual(size_groups_for_product("Produto inexistente"), {})

    def test_catalog_is_independent_copy(self):
        first = default_catalog()
        first["Camisas"]["products"] = ("Alterado",)
        self.assertEqual(default_catalog()["Camisas"]["products"], ("Camisa",))


if __name__ == "__main__":
    unittest.main()
