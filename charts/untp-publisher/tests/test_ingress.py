"""Render ingress rules without contacting a cluster."""

import subprocess
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[3]
CHART = ROOT / "charts" / "untp-publisher"


def render(*args):
    result = subprocess.run(
        [
            "helm", "template", "untp-publisher-service", str(CHART),
            "--show-only", "templates/backend/ingress.yaml",
            *args,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return yaml.safe_load(result.stdout)


class IngressTests(unittest.TestCase):
    def test_primary_host_alone_and_with_additional_hosts(self):
        primary = "--set=backend.host=primary.example.com"
        ingress = render(primary)
        self.assertEqual([rule["host"] for rule in ingress["spec"]["rules"]], ["primary.example.com"])

        ingress = render(
            primary,
            "--set=backend.additionalHosts[0]=one.example.com",
            "--set=backend.additionalHosts[1]=two.example.com",
        )
        rules = ingress["spec"]["rules"]
        self.assertEqual(
            [rule["host"] for rule in rules],
            ["primary.example.com", "one.example.com", "two.example.com"],
        )
        for rule in rules:
            service = rule["http"]["paths"][0]["backend"]["service"]
            self.assertEqual(service, {"name": "untp-publisher-service", "port": {"number": 8000}})

    def test_environment_tls_only_covers_vanity_host(self):
        for env in ("dev", "test", "prod"):
            with self.subTest(env=env):
                ingress = render("-f", str(ROOT / "deploy" / env / "values.yaml"))
                hosts = [rule["host"] for rule in ingress["spec"]["rules"]]
                gold = [host for host in hosts if host.endswith(".apps.gold.devops.gov.bc.ca")]
                vanity = [host for host in hosts if host.endswith(".nrs.gov.bc.ca")]
                self.assertEqual((len(gold), len(vanity)), (1, 1))
                self.assertEqual(
                    ingress["spec"]["tls"],
                    [{"hosts": vanity, "secretName": "untp-publisher-service-tls"}],
                )


if __name__ == "__main__":
    unittest.main()
