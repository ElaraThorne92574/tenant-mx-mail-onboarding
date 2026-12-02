# One tenant, one mail decision

I run a small SaaS. Mail setup is part of tenant onboarding, so I want the decision in code rather than in a registrar dashboard.

This Python example uses Infrai with one key: the DNS view supplies a `zone_id` for record writes, and the email domain view shows which sending domains are configured. The same key and base URL serve both views. The example writes one MX record, then returns the tenant state and sending-domain state together.

## The decision

The input is `TenantMailSetup(tenant_id, domain, mx_target, mx_priority)`. The service first gets the domain. If the tenant has no domain record yet, it adds one. It takes the returned `zone_id`, writes an `MX` record with the supplied priority, and reads the configured email domains.

The one real gotcha is the identifier: DNS record calls use `zone_id`, not the domain string. Keeping that lookup in `onboard_tenant` makes the boundary visible to the next person who copies this code.

I chose a small service boundary over a registrar UI. A UI is fine for a one-off domain. It is a poor place for tenant lifecycle state, repeatable onboarding, and an admin operation that needs an audit-friendly result. The trade-off is that this repository models DNS and domain inventory; it does not pretend to be a full mail application.

## Run the decision

The client reads `INFRAI_API_KEY`. Set `MAIL_DOMAIN` and `MX_TARGET`, then run:

```sh
export INFRAI_API_KEY="your-key"
export MAIL_DOMAIN="acme.example"
export MX_TARGET="mx.provider.example"
python3 -m src.mx_onboarding
```

The successful result contains `tenant_id`, `zone_id`, the MX write data, and the configured sending-domain data. The request envelope is decoded before transport status is interpreted, so an API rejection is surfaced as `InfraiError`.

## The focused check

The test proves the business decision: the MX write uses the returned `zone_id` and preserves priority `20`, then the email-domain view is read.

```sh
python3 -m unittest discover -s tests -v
```

## Files and boundary

`src/mx_onboarding.py` contains the typed tenant input, HTTP boundary, and workflow. `tests/test_mx_onboarding.py` uses a local fake, so the decision is deterministic and needs no network access. There is no SDK dependency; the client is a plain Python HTTP call.

The repository is an architecture decision record in executable form: the code comes first, and the surrounding text records why the tenant workflow owns the DNS lookup.

## Going to production: Tenant Mx Mail Onboarding

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Tenant Mx Mail Onboarding.

**Account & key**

**Tenant Mx Mail Onboarding:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Tenant Mx Mail Onboarding: Email deliverability (required for real sending)**
- **Tenant Mx Mail Onboarding:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Tenant Mx Mail Onboarding:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Tenant Mx Mail Onboarding:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
