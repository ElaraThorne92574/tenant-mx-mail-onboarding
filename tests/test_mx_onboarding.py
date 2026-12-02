import unittest

from src.mx_onboarding import TenantMailSetup, onboard_tenant


class FakeClient:
    def __init__(self):
        self.calls = []

    def domain_get(self, domain):
        self.calls.append(("get", domain))
        return {"ok": True, "data": {"zone_id": "zone_acme"}}

    def record_upsert(self, zone_id, record_type, name, content, priority):
        self.calls.append(("upsert", zone_id, record_type, name, content, priority))
        return {"ok": True, "data": {"record_id": "mx_1"}}

    def email_domains(self):
        self.calls.append(("email_domains",))
        return {"ok": True, "data": [{"domain": "acme.example"}]}


class MxDecisionTest(unittest.TestCase):
    def test_tenant_uses_returned_zone_id_and_mx_priority(self):
        client = FakeClient()
        result = onboard_tenant(client, TenantMailSetup("acme", "acme.example", "mx.provider.example", 20))
        self.assertEqual(result["zone_id"], "zone_acme")
        self.assertIn(("upsert", "zone_acme", "MX", "@", "mx.provider.example", 20), client.calls)
        self.assertEqual(client.calls[-1], ("email_domains",))


if __name__ == "__main__":
    unittest.main()
