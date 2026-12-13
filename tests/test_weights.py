"""Check component loading without downloading weights or importing torch."""
import unittest
from unittest.mock import Mock

from pnrg.core.weights import load_component_weights


class ComponentTests(unittest.TestCase):
    def setUp(self):
        self.component = Mock()
        self.component.named_parameters.return_value = [("weight", object()), ("bias", object())]

    def test_no_matching_parameter_is_an_error(self):
        for data in ({}, {"module.weight": 1}, {"state_dict": {"weight": 1}}):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, "No matching"):
                load_component_weights(self.component, data)
        self.component.load_state_dict.assert_not_called()

    def test_partial_load_warns(self):
        self.component.load_state_dict.return_value = (["bias"], ["unused"])
        with self.assertWarnsRegex(UserWarning, "1 missing and 1 unexpected"):
            load_component_weights(self.component, {"weight": 1, "unused": 2})

    def test_matching_weights_pass_through(self):
        data = {"weight": 1, "bias": 2}
        self.component.load_state_dict.return_value = ([], [])
        load_component_weights(self.component, data)
        self.component.load_state_dict.assert_called_once_with(data, strict=False)
