"""Render ingress rules without contacting a cluster."""

import subprocess
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[3]
CHART = ROOT / "charts" / "untp-publisher"


def render(*args, template="ingress"):
    result = subprocess.run(
        [
            "helm", "template", "untp-publisher-service", str(CHART),
            "--show-only", f"templates/backend/{template}.yaml",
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
        expected = {
            "dev": ("publisher-dev.nrs.gov.bc.ca", "untp-publisher-api-dev.apps.gold.devops.gov.bc.ca"),
            "test": ("publisher-test.nrs.gov.bc.ca", "untp-publisher-api-test.apps.gold.devops.gov.bc.ca"),
            "prod": ("publisher.nrs.gov.bc.ca", "untp-publisher-api.apps.gold.devops.gov.bc.ca"),
        }
        for env, (vanity, gold) in expected.items():
            with self.subTest(env=env):
                values = str(ROOT / "deploy" / env / "values.yaml")
                ingress = render("-f", values)
                hosts = [rule["host"] for rule in ingress["spec"]["rules"]]
                self.assertEqual(hosts, [vanity, gold])
                self.assertEqual(
                    ingress["spec"]["tls"],
                    [{"hosts": [vanity], "secretName": "untp-publisher-service-tls"}],
                )
                deployment = render("-f", values, template="deployment")
                variables = deployment["spec"]["template"]["spec"]["containers"][0]["env"]
                domain = next(item["value"] for item in variables if item["name"] == "PUBLISHER_DOMAIN")
                self.assertEqual(domain, vanity)


if __name__ == "__main__":
    unittest.main()
