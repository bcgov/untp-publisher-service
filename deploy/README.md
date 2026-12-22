# Deploy overlays

Environment-specific Helm values for the [`untp-publisher`](../charts/untp-publisher) chart. Merge an overlay with chart defaults:

```bash
cd charts/untp-publisher
helm dependency build
helm upgrade --install untp-publisher-service . \
  -f ../../deploy/<env>/values.yaml \
  -n f890b1-<env>
```

| Overlay | Namespace | Notes |
|---------|-----------|--------|
| `deploy/dev/values.yaml` | `f890b1-dev` | Shared with `tests-untp-ri`. Quota: [tests-untp `f890b1-dev-quota.md`](https://github.com/bcgov/tests-untp/blob/charts/deploy/f890b1-dev-quota.md). |
| `deploy/test/values.yaml` | `f890b1-test` | Traction/WebVH **test**. |
| `deploy/prod/values.yaml` | `f890b1-prod` | Traction/WebVH **prod**. |

All three overlays use image **[`v1.0.0`](https://github.com/bcgov/untp-publisher-service/releases/tag/v1.0.0)** and NRS CRM landing branding.

Use release name **`untp-publisher-service`** (matches `fullnameOverride`, Traction Secret naming, and MongoDB `customUser.existingSecret`). MongoDB Service: `untp-publisher-service-mongodb`.

MongoDB app-user credentials are **not** regenerated on every `helm upgrade`: set `mongodb.customUser.existingSecret` to `{release}-mongodb-custom-user-secret` so the parent chart owns the Secret (same `lookup` pattern as the Traction secret). The bundled CloudPirates subchart only uses `lookup` for the root admin password; its `custom-user-secret` template does not.

## Layout

| Path | Environment |
|------|-------------|
| `deploy/dev/values.yaml` | Development (BC Gov OpenShift Gold) |
| `deploy/test/values.yaml` | Test (BC Gov OpenShift Gold) |
| `deploy/prod/values.yaml` | Production (BC Gov OpenShift Gold) |

## Prerequisites

### Test suite mode (optional)

Set **`backend.testSuite: true`** to expose only **`GET /server/status`** and **`/test-suite/*`** (publisher API routes are not registered). Startup is unchanged: the pod still runs **`main.py`** and **`provision()`** (Traction + Mongo). MongoDB and the Traction Secret must be healthy.

### Traction

Required when **`backend.testSuite`** is false (and still needed at startup for provision even when true). Set **`backend.traction.apiUrl`** in values (non-secret). Create a Secret for the tenant credentials and reference it with **`backend.traction.existingSecret`**.

```yaml
backend:
  traction:
    existingSecret: untp-publisher-service-traction-tenant-info
    apiUrl: "https://traction-tenant-proxy-<env>.apps.silver.devops.gov.bc.ca"
```

```bash
kubectl create secret generic untp-publisher-service-traction-tenant-info \
  --from-literal=traction_tenant_id='<tenant-id>' \
  --from-literal=traction_api_key='<api-key>' \
  -n <namespace>
```

Default keys are `traction_tenant_id` and `traction_api_key` (`backend.traction.secretKeys`). When `existingSecret` is empty, Helm manages **`{fullname}-traction`** (e.g. `untp-publisher-service-traction`).

| Env | Traction tenant proxy |
|-----|------------------------|
| dev | `https://traction-tenant-proxy-dev.apps.silver.devops.gov.bc.ca` |
| test | `https://traction-tenant-proxy-test.apps.silver.devops.gov.bc.ca` |
| prod | `https://traction-tenant-proxy-prod.apps.silver.devops.gov.bc.ca` |

### WebVH / witness

Set under **`backend.environment`** (mapped to pod env by the Deployment):

```yaml
backend:
  environment:
    webvhServerUrl: "https://registry-<env>.digitaltrust.gov.bc.ca"  # prod: registry.digitaltrust.gov.bc.ca
    publisherWitnessId: "did:key:z6Mk…"
```

| Env | WebVH registry |
|-----|----------------|
| dev | `https://registry-dev.digitaltrust.gov.bc.ca` |
| test | `https://registry-test.digitaltrust.gov.bc.ca` |
| prod | `https://registry.digitaltrust.gov.bc.ca` |

Witness `did:key` values in the overlays match the former orgbook-publisher chart multikeys for each environment.

### Ingress / TLS

Each Ingress has edge termination and two hosts. `backend.host` is the primary
host and also sets `PUBLISHER_DOMAIN`; `backend.additionalHosts` adds an Ingress
rule without changing that origin.

| Namespace | Primary host | Additional host | Custom TLS host |
|-----------|--------------|-----------------|-----------------|
| `f890b1-dev` | `publisher-dev.nrs.gov.bc.ca` | `untp-publisher-api-dev.apps.gold.devops.gov.bc.ca` | `publisher-dev.nrs.gov.bc.ca` |
| `f890b1-test` | `publisher-test.nrs.gov.bc.ca` | `untp-publisher-api-test.apps.gold.devops.gov.bc.ca` | `publisher-test.nrs.gov.bc.ca` |
| `f890b1-prod` | `publisher.nrs.gov.bc.ca` | `untp-publisher-api.apps.gold.devops.gov.bc.ca` | `publisher.nrs.gov.bc.ca` |

Each namespace has a pre-provisioned `kubernetes.io/tls` Secret named
`untp-publisher-service-tls`. Only the vanity host belongs in `ingress.tls`:
the Gold host must remain outside that list so its Route uses the cluster's
default wildcard certificate. The OpenShift Ingress controller owns the
generated Routes; do not directly edit their certificates.

Traction tenant proxies remain on **Silver** even though the publisher Route is on Gold.

#### Certificate snapshot and ownership

As observed **2026-12-22**, each leaf certificate has a CN and DNS SAN
matching its vanity host above, issuer `SwissSign RSA TLS OV ICA 2026 - 1`,
and expires **2027-06-23** (test, prod) or **2027-07-05** (dev). This is a
snapshot, not a renewal schedule; check the current certificate and expiry.
The responsible renewal team, request process, and any automated renewal are
not verified. Confirm ownership and lead time with the service and platform
operators before expiry; do not assume automation.

#### Renew or replace a vanity certificate

1. Coordinate a change window and obtain an approved replacement for the
   exact vanity hostname, its private key, and the required intermediate
   chain. Use restricted files on a trusted workstation and the approved
   secret-handling and backup process; never commit PEM files, print keys, or
   put them in tickets or shell history. Keep a securely stored, authorized
   rollback copy of the previous certificate and key. Confirm the namespace
   and Secret in the table before making changes.
2. Verify the leaf's dates and SAN (`openssl x509 -in leaf.pem -noout -dates
   -ext subjectAltName`), and verify its chain and hostname against the
   appropriate trusted CA bundle:

   ```bash
   openssl verify -CAfile trusted-roots.pem -untrusted intermediates.pem \
     -verify_hostname "$HOST" leaf.pem
   ```

   Verify that the private key matches the leaf: compare the output hashes of
   `openssl x509 -in leaf.pem -pubkey -noout | openssl pkey -pubin -outform DER | openssl dgst -sha256`
   and `openssl pkey -in key.pem -pubout -outform DER | openssl dgst -sha256`.
   They must match. Prepare `fullchain.pem` with the leaf first, then the
   intermediate, then the cross-signed root "SwissSign RSA TLS Root CA 2022 - 1
   (Cross Signed By Gold 2)" from https://www.swisssign.com/en/support/ca-prod.html.
   Do not include the self-signed root: clients that trust it already have
   their own copy, and the rest won't trust it just because the site sends
   it. Ensure the key is usable without an
   interactive passphrase by the TLS Secret.
3. Replace both keys in the **existing** Secret in one operation (set `NS` and
   `HOST` from the table; use protected paths for the files):

   ```bash
   oc set data secret/untp-publisher-service-tls -n "$NS" \
     --from-file=tls.crt=fullchain.pem --from-file=tls.key=key.pem
   ```

   Do not use Helm to store certificate material in values. Do not change
   `ingress.tls` to include the Gold host.
4. Allow the Ingress controller to reconcile. Check the Ingress and generated
   Routes in that namespace without printing their TLS fields:

   ```bash
   oc get ingress untp-publisher-service -n "$NS"
   oc get routes -n "$NS" -o custom-columns=NAME:.metadata.name,HOST:.spec.host
   curl --fail --silent --show-error "https://$HOST/server/status"
   openssl s_client -connect "$HOST:443" -servername "$HOST" \
     -verify_hostname "$HOST" -verify_return_error </dev/null
   ```

   Check the served leaf's SAN, expiry and fingerprint against the
   replacement, and confirm the chain verifies. Also check the corresponding
   Gold host with TLS hostname verification and `/server/status`; it must still
   serve a valid cluster wildcard certificate. If propagation is delayed,
   inspect Ingress/Route events and admission status without printing Secret
   or Route TLS data. Escalate through the confirmed platform process.
5. Monitor expiry and HTTPS health for both hosts after the change. If
   verification fails, restore **both** previous files together using the same
   `oc set data` command and repeat the checks. Helm rollback alone does not
   restore this externally managed Secret. Remove temporary key files using
   the organization's secure handling procedure.

## Notes

- **`backend.host`** sets the Ingress host and the pod **`PUBLISHER_DOMAIN`** env var (hostname only, no `https://`; do not set `PUBLISHER_DOMAIN` under `backend.environment`).
- Overlays omit **HPA / autoscaling** fields from the legacy gitops chart; the current chart uses fixed `backend.replicaCount`.
- **MongoDB 8 memory:** overlays use a **768Mi** limit / **256Mi** request, WiredTiger `cacheSizeGB: 0.25`, and 30s probe periods. Namespace quotas count **requests** only — this stays well under the 2Gi long-running request quota without a quota increase. Do not drop the limit below ~768Mi without re-validating (384–512Mi has OOMKilled under `mongosh` probes).
