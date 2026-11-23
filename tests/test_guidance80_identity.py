import unittest
from portable.tier1_windows.guidance80_identity import (
    matches_requested_model, REQUESTED_MODEL, REPORTED_MODEL,
)


class IdentityMappingTests(unittest.TestCase):
    def test_exact_names(self):
        self.assertTrue(matches_requested_model([REQUESTED_MODEL]))
        self.assertTrue(matches_requested_model([REPORTED_MODEL]))

    def test_other_or_mixed_names_are_rejected(self):
        for names in ([], [""], ["other/model"], [REPORTED_MODEL + "-changed"],
                      [REQUESTED_MODEL, REPORTED_MODEL], [REPORTED_MODEL, REPORTED_MODEL]):
            with self.subTest(names=names):
                self.assertFalse(matches_requested_model(names))
