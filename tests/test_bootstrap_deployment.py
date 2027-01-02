import unittest
from dataclasses import fields, replace
from itertools import product

from ctm.bootstrap_deployment import Gate, Sources, assess_deployment
from ctm.bootstrap_models import Deployment, Fact, ModelError


class DeploymentTests(unittest.TestCase):
    def test_graph(self):
        names = [f.name for f in fields(Sources)]
        api = Deployment(bootstrap_binding_absent=Fact.YES)
        for values in product(Fact, repeat=5):
            src = Sources(**dict(zip(names, values, strict=True)))
            expected = Gate.BINDING_CLEAR if values == (Fact.YES,) * 5 else Gate.BLOCK
            self.assertIs(assess_deployment(api, src), expected)

    def test_api(self):
        src = Sources(**{f.name: Fact.YES for f in fields(Sources)})
        for v in (Fact.NO, Fact.UNKNOWN, Fact.MISSING):
            self.assertIs(
                assess_deployment(Deployment(bootstrap_binding_absent=v), src),
                Gate.BLOCK,
            )
        with self.assertRaises(ModelError):
            replace(src, masked_absent=True)
        self.assertIs(assess_deployment(None, src), Gate.BLOCK)
