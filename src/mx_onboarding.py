"""Small tenant onboarding flow for provider-managed mail DNS."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: object, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class TenantMailSetup:
    tenant_id: str
    domain: str
    mx_target: str
    mx_priority: int = 10


class InfraiClient:
    def __init__(self, key: str | None = None, base_url: str = "https://api.infrai.cc"):
        self.key = key or os.environ["INFRAI_API_KEY"]
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, *, query: dict[str, str] | None = None,
                 body: dict[str, object] | None = None, retry_reads: bool = True) -> dict[str, object]:
        url = f"{self.base_url}{path}"
        if query:
            url += "?" + urlencode(query)
        payload = None if body is None else json.dumps(body).encode()
        attempts = 3 if retry_reads and method == "GET" else 1
        for attempt in range(attempts):
            request = Request(url, data=payload, method=method)
            request.add_header("Authorization", f"Bearer {self.key}")
            request.add_header("Content-Type", "application/json")
            try:
                with urlopen(request, timeout=20) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode())
                    return self._decode(envelope, status)
            except HTTPError as error:
                envelope = json.loads(error.read().decode())
                if isinstance(envelope, dict) and not envelope.get("ok", False):
                    if error.code == 429 and attempt + 1 < attempts:
                        delay = int(error.headers.get("Retry-After", "1"))
                        time.sleep(max(delay, 2 ** attempt))
                        continue
                    raise InfraiError(str(envelope.get("error", {}).get("code", "REQUEST_REJECTED")), envelope.get("error"), error.code)
                raise
            except URLError:
                if attempt + 1 == attempts:
                    raise
                time.sleep(2 ** attempt)
        raise RuntimeError("request attempts exhausted")

    @staticmethod
    def _decode(envelope: object, status: int) -> dict[str, object]:
        if not isinstance(envelope, dict):
            raise InfraiError("INVALID_RESPONSE", envelope, status)
        if not envelope.get("ok", False):
            error = envelope.get("error", {})
            code = error.get("code", "REQUEST_REJECTED") if isinstance(error, dict) else "REQUEST_REJECTED"
            raise InfraiError(str(code), error, status)
        return envelope

    def domain_get(self, domain: str) -> dict[str, object]:
        return self._request("GET", "/v1/dns/domain/get", query={"domain": domain})

    def domain_add(self, domain: str) -> dict[str, object]:
        return self._request("POST", "/v1/dns/domain/add", body={"domain": domain})

    def record_upsert(self, zone_id: str, record_type: str, name: str, content: str, priority: int) -> dict[str, object]:
        return self._request("PUT", "/v1/dns/record/upsert", body={
            "zone_id": zone_id, "record_type": record_type, "name": name,
            "content": content, "priority": priority,
        }, retry_reads=False)

    def email_domains(self) -> dict[str, object]:
        return self._request("GET", "/v1/email/domain/list")


def _zone_id(envelope: dict[str, object]) -> str:
    data = envelope.get("data", {})
    if not isinstance(data, dict) or not isinstance(data.get("zone_id"), str):
        raise ValueError("domain response did not contain zone_id")
    return data["zone_id"]


def onboard_tenant(client: InfraiClient, setup: TenantMailSetup) -> dict[str, object]:
    """Return the DNS write and configured sending-domain view for one tenant."""
    try:
        domain = client.domain_get(setup.domain)
    except InfraiError as error:
        if error.status != 404:
            raise
        domain = client.domain_add(setup.domain)
    zone_id = _zone_id(domain)
    mx = client.record_upsert(zone_id, "MX", "@", setup.mx_target, setup.mx_priority)
    sending_domains = client.email_domains()
    return {"tenant_id": setup.tenant_id, "domain": setup.domain, "zone_id": zone_id,
            "mx": mx.get("data"), "sending_domains": sending_domains.get("data")}


def main() -> None:
    setup = TenantMailSetup(os.environ.get("TENANT_ID", "acme"), os.environ["MAIL_DOMAIN"], os.environ["MX_TARGET"])
    print(json.dumps(onboard_tenant(InfraiClient(), setup), indent=2))


if __name__ == "__main__":
    main()
