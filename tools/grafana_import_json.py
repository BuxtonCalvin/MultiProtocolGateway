from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import NotRequired, TypedDict, cast

SECRETS_FILE: Path = Path(__file__).with_name("grafana_secrets.txt")
JSON_FILE: Path = Path(__file__).with_name("grafana_alert_rules_updated.json")


class GrafanaFolder(TypedDict):
    title: str
    uid: str


class AlertRule(TypedDict, total=False):
    uid: str
    title: str
    condition: str
    data: list[dict[str, object]]
    dashboardUid: str
    panelId: int
    noDataState: str
    execErrState: str
    keepFiringFor: str
    annotations: dict[str, str]
    isPaused: bool
    notification_settings: dict[str, object]
    missing_series_evals_to_resolve: int
    folderUID: str
    ruleGroup: str
    provenance: str


class ExportedRuleGroup(TypedDict):
    orgId: NotRequired[int]
    name: str
    folder: str
    interval: str | int
    rules: list[AlertRule]


class ExportedAlertFile(TypedDict):
    apiVersion: NotRequired[int]
    groups: list[ExportedRuleGroup]


class ProvisioningGroupPayload(TypedDict):
    title: str
    folderUid: str
    interval: int
    rules: list[AlertRule]


def load_secrets(secrets_path: Path) -> dict[str, str]:
    if not secrets_path.is_file():
        msg: str = f"Secrets file not found: {secrets_path}"
        raise FileNotFoundError(msg)

    secrets: dict[str, str] = {}
    for raw_line in secrets_path.read_text(encoding="utf-8").splitlines():
        line: str = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        secrets[key.strip()] = value.strip().strip("\"'")
    return secrets


def _validate_http_url(url: str) -> None:
    parsed: urllib.parse.ParseResult = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        msg: str = f"Invalid URL scheme: {parsed.scheme!r} in {url}"
        raise ValueError(msg)


def api_request(
    base_url: str,
    api_token: str,
    path: str,
    method: str = "GET",
    payload: object | None = None,
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, object]:
    full_url: str = f"{base_url.rstrip('/')}{path}"
    _validate_http_url(full_url)

    headers: dict[str, str] = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json",
    }
    if extra_headers is not None:
        headers.update(extra_headers)

    body: bytes | None = (
        json.dumps(payload).encode("utf-8") if payload is not None else None
    )
    req: urllib.request.Request = urllib.request.Request(  # noqa: S310
        full_url,
        data=body,
        headers=headers,
        method=method,
    )
    with urllib.request.urlopen(req) as resp:  # noqa: S310
        status_code: int = int(resp.status)
        raw_bytes: bytes = resp.read()
        raw_text: str = raw_bytes.decode("utf-8")
        parsed: object = json.loads(raw_text) if raw_text else None
        return status_code, parsed


def parse_interval_seconds(val: str | int) -> int:
    if isinstance(val, int):
        return val
    cleaned: str = val.strip().lower()
    if cleaned.endswith("s"):
        return int(cleaned[:-1])
    if cleaned.endswith("m"):
        return int(cleaned[:-1]) * 60
    if cleaned.endswith("h"):
        return int(cleaned[:-1]) * 3600
    return int(cleaned)


def fetch_folder_map(base_url: str, api_token: str) -> dict[str, str]:
    _: int
    raw_folders: object
    _, raw_folders = api_request(base_url, api_token, "/api/folders")
    if not isinstance(raw_folders, list):
        msg: str = "Expected a JSON list from /api/folders"
        raise TypeError(msg)

    folder_items: list[object] = cast(list[object], raw_folders)
    folder_map: dict[str, str] = {}
    for item in folder_items:
        if isinstance(item, dict):
            typed_item: dict[str, object] = cast(dict[str, object], item)
            title: object = typed_item.get("title")
            uid: object = typed_item.get("uid")
            if isinstance(title, str) and isinstance(uid, str):
                folder_map[title] = uid
    return folder_map


def fetch_existing_rule_uids(base_url: str, api_token: str) -> dict[str, str]:
    _: int
    raw_rules: object
    _, raw_rules = api_request(base_url, api_token, "/api/v1/provisioning/alert-rules")
    if not isinstance(raw_rules, list):
        msg: str = "Expected a JSON list from /api/v1/provisioning/alert-rules"
        raise TypeError(msg)

    rule_items: list[object] = cast(list[object], raw_rules)
    existing: dict[str, str] = {}
    for item in rule_items:
        if isinstance(item, dict):
            typed_item: dict[str, object] = cast(dict[str, object], item)
            uid: object = typed_item.get("uid")
            title: object = typed_item.get("title")
            if isinstance(uid, str) and isinstance(title, str):
                existing[uid] = title
    return existing


def load_export_file(filepath: Path) -> ExportedAlertFile:
    raw_data: object = json.loads(filepath.read_text(encoding="utf-8"))
    if not isinstance(raw_data, dict):
        msg: str = (
            f"Expected top-level JSON object in {filepath}, "
            f"got {type(raw_data).__name__}"
        )
        raise TypeError(msg)

    return cast(ExportedAlertFile, raw_data)


def parse_args() -> bool:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Import Grafana alert rules from JSON (dry-run by default)."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Push changes to Grafana via PUT (omit for read-only dry run).",
    )
    args: argparse.Namespace = parser.parse_args()
    return bool(args.apply)


def main() -> None:
    apply_changes: bool = parse_args()
    mode_label: str = "APPLY (LIVE PUT)" if apply_changes else "DRY-RUN (READ-ONLY)"
    print(f"=== Grafana Alert Rules Import [{mode_label}] ===")

    secrets: dict[str, str] = load_secrets(SECRETS_FILE)
    base_url: str = secrets.get("GRAFANA_URL", "http://localhost:3000")
    api_token: str = secrets.get("GRAFANA_TOKEN", "")
    if not api_token:
        msg: str = f"GRAFANA_TOKEN missing or empty in {SECRETS_FILE}"
        raise RuntimeError(msg)

    print(f"Target Grafana: {base_url}")
    folder_map: dict[str, str] = fetch_folder_map(base_url, api_token)
    existing_rules: dict[str, str] = fetch_existing_rule_uids(base_url, api_token)
    print(
        f"Auth OK | Folders found: {len(folder_map)} | "
        f"Existing rules in Postgres: {len(existing_rules)}\n"
    )

    data: ExportedAlertFile = load_export_file(JSON_FILE)

    for group in data.get("groups", []):
        folder_title: str = group["folder"]
        folder_uid: str | None = folder_map.get(folder_title)
        if folder_uid is None:
            print(
                f"[SKIP] Folder '{folder_title}' not found in Grafana. "
                f"Available: {list(folder_map.keys())}"
            )
            continue

        group_name: str = group["name"]
        interval_sec: int = parse_interval_seconds(group["interval"])

        cleaned_rules: list[AlertRule] = []
        for rule in group.get("rules", []):
            rule.pop("provenance", None)
            rule["folderUID"] = folder_uid
            rule["ruleGroup"] = group_name
            cleaned_rules.append(rule)

        if not apply_changes:
            print(
                f"[DRY-RUN] Group '{folder_title} / {group_name}' "
                f"(folderUid={folder_uid}, interval={interval_sec}s, "
                f"rules={len(cleaned_rules)}):"
            )
            for rule in cleaned_rules:
                r_uid: str = rule.get("uid", "<missing-uid>")
                r_title: str = rule.get("title", "<untitled>")
                action: str = (
                    "UPDATE existing" if r_uid in existing_rules else "CREATE new"
                )
                print(f"   - [{action}] {r_title} (uid={r_uid})")
            continue

        payload: ProvisioningGroupPayload = {
            "title": group_name,
            "folderUid": folder_uid,
            "interval": interval_sec,
            "rules": cleaned_rules,
        }

        encoded_group: str = urllib.parse.quote(group_name, safe="")
        endpoint: str = (
            f"/api/v1/provisioning/folder/{folder_uid}/rule-groups/{encoded_group}"
        )

        try:
            status: int
            status, _ = api_request(
                base_url,
                api_token,
                endpoint,
                method="PUT",
                payload=payload,
                extra_headers={"X-Disable-Provenance": "true"},
            )
            print(
                f"[OK] Updated '{folder_title} / {group_name}' "
                f"({len(cleaned_rules)} rules, HTTP {status})"
            )
        except urllib.error.HTTPError as exc:
            err_body: str = exc.read().decode("utf-8", errors="replace")
            print(
                f"[ERROR] '{folder_title} / {group_name}': "
                f"HTTP {exc.code} - {err_body}"
            )

    if not apply_changes:
        print(
            "\nDry run complete. No rules were modified. "
            "Run with --apply to push changes."
        )


if __name__ == "__main__":
    main()
