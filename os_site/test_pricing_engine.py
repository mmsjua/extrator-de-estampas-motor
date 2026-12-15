import unittest
from pricing_engine import quote

class PricingTests(unittest.TestCase):
    def test_tiers(self):
        tiers=[{"min_quantity":10,"unit_price":"35"},{"min_quantity":20,"unit_price":"28"}]
        self.assertEqual(quote("45",9,tiers)["selected_total"],"405.00")
        self.assertEqual(quote("45",10,tiers)["selected_total"],"350.00")
        self.assertEqual(quote("45",19,tiers)["selected_total"],"665.00")
        self.assertEqual(quote("45",20,tiers)["selected_total"],"560.00")
        self.assertEqual(quote("45",10,tiers,"full")["selected_total"],"450.00")
    def test_bad_quantity(self):
        with self.assertRaises(ValueError): quote("45",0)
if __name__=="__main__": unittest.main()
