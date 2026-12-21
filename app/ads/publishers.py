"""Meta Ads Marketing API & Google Ads API account verification, publishing, and pause adapters."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from typing import Any, Optional

import httpx

from app.ads.media_gen import resolve_ads_media_file
from app.ads.models import (
    AdCampaignWorkspace,
    AdConceptSpec,
    GeneratedAdAsset,
    PlatformPublishReceipt,
    PublishStatusMode,
)
from app.config import Settings

logger = logging.getLogger(__name__)

META_GRAPH_VERSION = "v21.0"
META_GRAPH_BASE = f"https://graph.facebook.com/{META_GRAPH_VERSION}"

_META_OBJECTIVE_MAP = {
    "LEADS": "OUTCOME_LEADS",
    "SALES": "OUTCOME_SALES",
    "TRAFFIC": "OUTCOME_TRAFFIC",
    "AWARENESS": "OUTCOME_AWARENESS",
}


def _normalize_meta_account_id(raw_id: str) -> str:
    cleaned = raw_id.strip()
    return cleaned if cleaned.startswith("act_") else f"act_{cleaned}"


def _normalize_google_customer_id(raw_id: str) -> str:
    return "".join(ch for ch in raw_id if ch.isdigit())


async def verify_meta_account(
    *,
    ad_account_id: str,
    access_token: str,
    http_client: httpx.AsyncClient,
) -> tuple[bool, str, str, str]:
    """Verify Meta Ad Account token and fetch account name & currency."""
    act_id = _normalize_meta_account_id(ad_account_id)
    try:
        resp = await http_client.get(
            f"{META_GRAPH_BASE}/{act_id}",
            params={
                "fields": "name,currency,account_status",
                "access_token": access_token.strip(),
            },
            timeout=10.0,
        )
        data = resp.json()
        if resp.status_code >= 400 or "error" in data:
            err_msg = data.get("error", {}).get("message") or f"HTTP {resp.status_code}"
            return False, "", "USD", f"Meta verification failed: {err_msg}"
        return (
            True,
            str(data.get("name") or act_id),
            str(data.get("currency") or "USD"),
            "Verified via Meta Marketing API.",
        )
    except Exception as exc:
        return False, "", "USD", f"Could not reach Meta Graph API: {exc}"


async def verify_google_account(
    *,
    customer_id: str,
    login_customer_id: str,
    developer_token: str,
    access_token: str,
    settings: Settings,
    http_client: httpx.AsyncClient,
) -> tuple[bool, str, str, str]:
    """Verify Google Ads credentials via GAQL customer query."""
    cid = _normalize_google_customer_id(customer_id)
    if not cid:
        return False, "", "USD", "Invalid Google Ads Customer ID."

    headers = {
        "Authorization": f"Bearer {access_token.strip()}",
        "developer-token": developer_token.strip(),
        "Content-Type": "application/json",
    }
    lcid = _normalize_google_customer_id(login_customer_id)
    if lcid:
        headers["login-customer-id"] = lcid

    url = f"{settings.google_ads_base_url.rstrip('/')}/customers/{cid}/googleAds:search"
    try:
        resp = await http_client.post(
            url,
            headers=headers,
            json={"query": "SELECT customer.id, customer.descriptive_name, customer.currency_code FROM customer LIMIT 1"},
            timeout=10.0,
        )
        data = resp.json()
        if resp.status_code >= 400:
            err_msg = data.get("error", {}).get("message") or f"HTTP {resp.status_code}"
            return False, "", "USD", f"Google Ads verification failed: {err_msg}"
        results = data.get("results") or []
        cust = results[0].get("customer", {}) if results else {}
        return (
            True,
            str(cust.get("descriptiveName") or cid),
            str(cust.get("currencyCode") or "USD"),
            "Verified via Google Ads API.",
        )
    except Exception as exc:
        return False, "", "USD", f"Could not reach Google Ads API: {exc}"


async def publish_to_meta(
    *,
    campaign: AdCampaignWorkspace,
    concept: AdConceptSpec,
    asset: Optional[GeneratedAdAsset],
    creds: Optional[dict[str, Any]],
    launch_status: PublishStatusMode,
    destination_url: str,
    http_client: httpx.AsyncClient,
) -> PlatformPublishReceipt:
    """Publish Campaign -> AdSet -> AdCreative -> Ad to Meta Marketing API."""
    if not creds:
        return PlatformPublishReceipt(
            platform="meta",
            status="blocked",
            launch_mode=launch_status,
            message="Meta Ads account not connected. Connect your Meta Access Token, Ad Account ID, and Page ID in Connected Ad Accounts.",
            rollback_action="No remote mutation occurred.",
        )

    act_id = _normalize_meta_account_id(creds["account_identifier"])
    page_id = (creds.get("secondary_identifier") or "").strip()
    token = creds["access_token"].strip()

    if not page_id:
        return PlatformPublishReceipt(
            platform="meta",
            status="blocked",
            launch_mode=launch_status,
            message="Meta Page ID is required to create Meta Ad Creatives. Update your Meta connection with a Page ID.",
            rollback_action="No remote mutation occurred.",
        )

    link_url = destination_url.strip() or campaign.request.website_url.strip() or "https://example.com"
    daily_budget_minor = max(100, int(round(campaign.unit_economics.meta_daily_split * 100)))
    objective = _META_OBJECTIVE_MAP.get(campaign.request.objective, "OUTCOME_LEADS")

    try:
        # 1. Upload image/video if binary PNG/JPG/MP4 exists
        image_hash: Optional[str] = None
        video_id: Optional[str] = None
        if asset and not asset.is_fallback_preview:
            media_path = resolve_ads_media_file(campaign.campaign_id, asset.file_name)
            if media_path and asset.media_type == "image" and asset.mime_type != "image/svg+xml":
                up = await http_client.post(
                    f"{META_GRAPH_BASE}/{act_id}/adimages",
                    data={"access_token": token},
                    files={"filename": (asset.file_name, media_path.read_bytes(), asset.mime_type)},
                    timeout=20.0,
                )
                up_data = up.json()
                images_map = up_data.get("images") or {}
                if images_map:
                    first_entry = next(iter(images_map.values()))
                    image_hash = first_entry.get("hash")
            elif media_path and asset.media_type == "video":
                up = await http_client.post(
                    f"{META_GRAPH_BASE}/{act_id}/advideos",
                    data={"access_token": token, "title": concept.meta_headline},
                    files={"source": (asset.file_name, media_path.read_bytes(), asset.mime_type or "video/mp4")},
                    timeout=45.0,
                )
                up_data = up.json()
                video_id = up_data.get("id")

        # 2. Create Campaign
        c_resp = await http_client.post(
            f"{META_GRAPH_BASE}/{act_id}/campaigns",
            data={
                "name": f"{campaign.request.business_name} - {concept.title}",
                "objective": objective,
                "status": launch_status,
                "special_ad_categories": "[]",
                "access_token": token,
            },
            timeout=15.0,
        )
        c_data = c_resp.json()
        if c_resp.status_code >= 400 or "id" not in c_data:
            err = c_data.get("error", {}).get("message") or json.dumps(c_data)[:250]
            return PlatformPublishReceipt(
                platform="meta",
                status="failed",
                launch_mode=launch_status,
                message=f"Meta campaign creation failed: {err}",
                rollback_action="No campaign persisted remotely.",
            )
        remote_campaign_id = str(c_data["id"])

        # 3. Create AdSet
        targeting = json.dumps({"geo_locations": {"countries": [campaign.request.target_country.upper()]}})
        as_resp = await http_client.post(
            f"{META_GRAPH_BASE}/{act_id}/adsets",
            data={
                "name": f"{concept.angle} - {campaign.request.target_country}",
                "campaign_id": remote_campaign_id,
                "daily_budget": str(daily_budget_minor),
                "billing_event": "IMPRESSIONS",
                "optimization_goal": "LINK_CLICKS" if campaign.request.objective == "TRAFFIC" else "OFFSITE_CONVERSIONS",
                "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
                "targeting": targeting,
                "status": launch_status,
                "access_token": token,
            },
            timeout=15.0,
        )
        as_data = as_resp.json()
        if as_resp.status_code >= 400 or "id" not in as_data:
            err = as_data.get("error", {}).get("message") or json.dumps(as_data)[:250]
            return PlatformPublishReceipt(
                platform="meta",
                status="failed",
                launch_mode=launch_status,
                remote_campaign_id=remote_campaign_id,
                message=f"Meta ad set creation failed: {err}",
                rollback_action=f"Pause campaign {remote_campaign_id}.",
            )
        remote_adset_id = str(as_data["id"])

        # 4. Create AdCreative
        link_data: dict[str, Any] = {
            "link": link_url,
            "message": concept.meta_primary_text,
            "name": concept.meta_headline,
            "description": concept.meta_description,
            "call_to_action": {"type": "LEARN_MORE", "value": {"link": link_url}},
        }
        if image_hash:
            link_data["image_hash"] = image_hash
        object_story: dict[str, Any] = {"page_id": page_id}
        if video_id:
            object_story["video_data"] = {
                "video_id": video_id,
                "message": concept.meta_primary_text,
                "title": concept.meta_headline,
                "call_to_action": {"type": "LEARN_MORE", "value": {"link": link_url}},
            }
        else:
            object_story["link_data"] = link_data

        cr_resp = await http_client.post(
            f"{META_GRAPH_BASE}/{act_id}/adcreatives",
            data={
                "name": f"{concept.title} Creative",
                "object_story_spec": json.dumps(object_story),
                "access_token": token,
            },
            timeout=15.0,
        )
        cr_data = cr_resp.json()
        if cr_resp.status_code >= 400 or "id" not in cr_data:
            err = cr_data.get("error", {}).get("message") or json.dumps(cr_data)[:250]
            return PlatformPublishReceipt(
                platform="meta",
                status="failed",
                launch_mode=launch_status,
                remote_campaign_id=remote_campaign_id,
                remote_adset_or_group_id=remote_adset_id,
                message=f"Meta creative creation failed: {err}",
                rollback_action=f"Pause campaign {remote_campaign_id}.",
            )
        remote_creative_id = str(cr_data["id"])

        # 5. Create Ad
        ad_resp = await http_client.post(
            f"{META_GRAPH_BASE}/{act_id}/ads",
            data={
                "name": f"{concept.title} Ad",
                "adset_id": remote_adset_id,
                "creative": json.dumps({"creative_id": remote_creative_id}),
                "status": launch_status,
                "access_token": token,
            },
            timeout=15.0,
        )
        ad_data = ad_resp.json()
        remote_ad_id = str(ad_data["id"]) if ad_resp.status_code < 400 and "id" in ad_data else None
        if not remote_ad_id:
            err = ad_data.get("error", {}).get("message") or json.dumps(ad_data)[:250]
            return PlatformPublishReceipt(
                platform="meta",
                status="failed",
                launch_mode=launch_status,
                remote_campaign_id=remote_campaign_id,
                remote_adset_or_group_id=remote_adset_id,
                remote_creative_id=remote_creative_id,
                message=f"Meta ad creation failed: {err}",
                rollback_action=f"Pause campaign {remote_campaign_id}.",
            )

        return PlatformPublishReceipt(
            platform="meta",
            status="published",
            launch_mode=launch_status,
            remote_campaign_id=remote_campaign_id,
            remote_adset_or_group_id=remote_adset_id,
            remote_creative_id=remote_creative_id,
            remote_ad_id=remote_ad_id,
            message=f"Published to Meta Ads ({act_id}) in {launch_status} status.",
            rollback_action=f"Pause campaign {remote_campaign_id} via Ads Manager or the Pause button.",
            published_at=datetime.now(timezone.utc).isoformat(),
        )
    except Exception as exc:
        return PlatformPublishReceipt(
            platform="meta",
            status="failed",
            launch_mode=launch_status,
            message=f"Meta publish error: {exc}",
            rollback_action="Verify Meta Ads Manager for partial objects.",
        )


async def publish_to_google(
    *,
    campaign: AdCampaignWorkspace,
    concept: AdConceptSpec,
    creds: Optional[dict[str, Any]],
    launch_status: PublishStatusMode,
    destination_url: str,
    settings: Settings,
    http_client: httpx.AsyncClient,
) -> PlatformPublishReceipt:
    """Publish Budget -> Campaign -> AdGroup -> Responsive Search Ad to Google Ads REST API."""
    if not creds:
        return PlatformPublishReceipt(
            platform="google",
            status="blocked",
            launch_mode=launch_status,
            message="Google Ads account not connected. Connect your Customer ID, Developer Token, and OAuth Access Token in Connected Ad Accounts.",
            rollback_action="No remote mutation occurred.",
        )

    cid = _normalize_google_customer_id(creds["account_identifier"])
    headers = {
        "Authorization": f"Bearer {creds['access_token'].strip()}",
        "developer-token": creds["developer_token"].strip(),
        "Content-Type": "application/json",
    }
    lcid = _normalize_google_customer_id(creds.get("secondary_identifier", ""))
    if lcid:
        headers["login-customer-id"] = lcid

    base = f"{settings.google_ads_base_url.rstrip('/')}/customers/{cid}"
    google_status = "ENABLED" if launch_status == "ACTIVE" else "PAUSED"
    daily_micros = max(1_000_000, int(round(campaign.unit_economics.google_daily_split * 1_000_000)))
    final_url = destination_url.strip() or campaign.request.website_url.strip() or "https://example.com"

    try:
        # 1. Create CampaignBudget
        b_resp = await http_client.post(
            f"{base}/campaignBudgets:mutate",
            headers=headers,
            json={
                "operations": [{
                    "create": {
                        "name": f"{campaign.request.business_name} Budget {campaign.campaign_id[:6]}",
                        "amountMicros": str(daily_micros),
                        "deliveryMethod": "STANDARD",
                    }
                }]
            },
            timeout=15.0,
        )
        b_data = b_resp.json()
        if b_resp.status_code >= 400 or not b_data.get("results"):
            err = b_data.get("error", {}).get("message") or json.dumps(b_data)[:250]
            return PlatformPublishReceipt(
                platform="google",
                status="failed",
                launch_mode=launch_status,
                message=f"Google Ads budget creation failed: {err}",
                rollback_action="No remote campaign created.",
            )
        budget_res = b_data["results"][0]["resourceName"]

        # 2. Create Search Campaign
        c_resp = await http_client.post(
            f"{base}/campaigns:mutate",
            headers=headers,
            json={
                "operations": [{
                    "create": {
                        "name": f"{campaign.request.business_name} - {concept.title}",
                        "advertisingChannelType": "SEARCH",
                        "status": google_status,
                        "manualCpc": {"enhancedCpcEnabled": False},
                        "campaignBudget": budget_res,
                        "networkSettings": {
                            "targetGoogleSearch": True,
                            "targetSearchNetwork": False,
                            "targetContentNetwork": False,
                        },
                    }
                }]
            },
            timeout=15.0,
        )
        c_data = c_resp.json()
        if c_resp.status_code >= 400 or not c_data.get("results"):
            err = c_data.get("error", {}).get("message") or json.dumps(c_data)[:250]
            return PlatformPublishReceipt(
                platform="google",
                status="failed",
                launch_mode=launch_status,
                message=f"Google Ads campaign creation failed: {err}",
                rollback_action="No campaign created.",
            )
        camp_res = c_data["results"][0]["resourceName"]
        remote_campaign_id = camp_res.rsplit("/", 1)[-1]

        # 3. Create AdGroup
        ag_resp = await http_client.post(
            f"{base}/adGroups:mutate",
            headers=headers,
            json={
                "operations": [{
                    "create": {
                        "name": f"{concept.angle} Ad Group",
                        "campaign": camp_res,
                        "status": google_status,
                        "type": "SEARCH_STANDARD",
                    }
                }]
            },
            timeout=15.0,
        )
        ag_data = ag_resp.json()
        if ag_resp.status_code >= 400 or not ag_data.get("results"):
            err = ag_data.get("error", {}).get("message") or json.dumps(ag_data)[:250]
            return PlatformPublishReceipt(
                platform="google",
                status="failed",
                launch_mode=launch_status,
                remote_campaign_id=remote_campaign_id,
                message=f"Google Ads ad group creation failed: {err}",
                rollback_action=f"Pause campaign {remote_campaign_id}.",
            )
        ag_res = ag_data["results"][0]["resourceName"]
        remote_ag_id = ag_res.rsplit("/", 1)[-1]

        # 4. Create Responsive Search Ad
        headlines = [{"text": h[:30]} for h in (concept.google_headlines[:15] or [campaign.request.business_name[:30], "Get Started Today", "Request a Quote"])]
        while len(headlines) < 3:
            headlines.append({"text": f"Trusted {campaign.request.industry}"[:30]})
        descriptions = [{"text": d[:90]} for d in (concept.google_descriptions[:4] or [campaign.request.offer_summary[:90], "Contact our team today for details."])]
        while len(descriptions) < 2:
            descriptions.append({"text": "Fast response & tailored service."})

        ad_resp = await http_client.post(
            f"{base}/adGroupAds:mutate",
            headers=headers,
            json={
                "operations": [{
                    "create": {
                        "adGroup": ag_res,
                        "status": google_status,
                        "ad": {
                            "finalUrls": [final_url],
                            "responsiveSearchAd": {
                                "headlines": headlines,
                                "descriptions": descriptions,
                            },
                        },
                    }
                }]
            },
            timeout=15.0,
        )
        ad_data = ad_resp.json()
        remote_ad_id = ad_data["results"][0]["resourceName"].rsplit("/", 1)[-1] if ad_resp.status_code < 400 and ad_data.get("results") else None

        # 5. Add Phrase-match keywords
        if concept.google_keywords:
            kw_ops = [
                {
                    "create": {
                        "adGroup": ag_res,
                        "status": "ENABLED",
                        "keyword": {"text": kw[:80], "matchType": "PHRASE"},
                    }
                }
                for kw in concept.google_keywords[:10]
            ]
            await http_client.post(
                f"{base}/adGroupCriteria:mutate",
                headers=headers,
                json={"operations": kw_ops},
                timeout=15.0,
            )

        return PlatformPublishReceipt(
            platform="google",
            status="published",
            launch_mode=launch_status,
            remote_campaign_id=remote_campaign_id,
            remote_adset_or_group_id=remote_ag_id,
            remote_ad_id=remote_ad_id,
            message=f"Published Search campaign to Google Ads ({cid}) in {google_status} status.",
            rollback_action=f"Pause campaign {remote_campaign_id} via Google Ads or the Pause button.",
            published_at=datetime.now(timezone.utc).isoformat(),
        )
    except Exception as exc:
        return PlatformPublishReceipt(
            platform="google",
            status="failed",
            launch_mode=launch_status,
            message=f"Google Ads publish error: {exc}",
            rollback_action="Check Google Ads account for partial objects.",
        )


async def pause_remote_campaign(
    *,
    platform: str,
    remote_campaign_id: str,
    creds: dict[str, Any],
    settings: Settings,
    http_client: httpx.AsyncClient,
) -> tuple[bool, str]:
    """Reversibly pause a live Meta or Google Ads campaign (never delete)."""
    try:
        if platform == "meta":
            resp = await http_client.post(
                f"{META_GRAPH_BASE}/{remote_campaign_id}",
                data={"status": "PAUSED", "access_token": creds["access_token"].strip()},
                timeout=10.0,
            )
            if resp.status_code < 400:
                return True, f"Meta campaign {remote_campaign_id} paused."
            return False, f"Meta pause failed: {resp.text[:200]}"
        if platform == "google":
            cid = _normalize_google_customer_id(creds["account_identifier"])
            headers = {
                "Authorization": f"Bearer {creds['access_token'].strip()}",
                "developer-token": creds["developer_token"].strip(),
                "Content-Type": "application/json",
            }
            lcid = _normalize_google_customer_id(creds.get("secondary_identifier", ""))
            if lcid:
                headers["login-customer-id"] = lcid
            res_name = f"customers/{cid}/campaigns/{remote_campaign_id}"
            resp = await http_client.post(
                f"{settings.google_ads_base_url.rstrip('/')}/customers/{cid}/campaigns:mutate",
                headers=headers,
                json={
                    "operations": [{
                        "update": {"resourceName": res_name, "status": "PAUSED"},
                        "updateMask": "status",
                    }]
                },
                timeout=10.0,
            )
            if resp.status_code < 400:
                return True, f"Google Ads campaign {remote_campaign_id} paused."
            return False, f"Google Ads pause failed: {resp.text[:200]}"
    except Exception as exc:
        return False, str(exc)
    return False, f"Unsupported platform: {platform}"
