"""Ad creative image & video generator using Gemini Interactions API with safe SVG fallback."""

from __future__ import annotations

import base64
from html import escape
import logging
from pathlib import Path
from typing import Optional
from uuid import uuid4

from google import genai

from app.ads.models import AdCampaignWorkspace, AdConceptSpec, GeneratedAdAsset
from app.config import BASE_DIR, Settings

logger = logging.getLogger(__name__)

ADS_MEDIA_DIR = BASE_DIR / "data" / "ads_media"

UPLOAD_IMAGE_EXTS: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

UPLOAD_VIDEO_EXTS: dict[str, str] = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}

_MIME_TO_EXT: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
}

MAX_UPLOAD_BYTES = 100 * 1024 * 1024


def save_uploaded_ad_media(
    *,
    campaign: AdCampaignWorkspace,
    original_file_name: str,
    content_type: str,
    data: bytes,
    concept_id: Optional[str] = None,
    aspect_ratio: str = "1:1",
) -> GeneratedAdAsset:
    """Validate and store a user-uploaded ad image or video for a campaign."""
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Uploaded file exceeds the 100 MB limit.")

    safe_name = Path(original_file_name or "creative").name
    ext = Path(safe_name).suffix.lower()
    norm_ct = (content_type or "").split(";")[0].strip().lower()
    if ext not in UPLOAD_IMAGE_EXTS and ext not in UPLOAD_VIDEO_EXTS:
        ext = _MIME_TO_EXT.get(norm_ct, "")

    if ext in UPLOAD_IMAGE_EXTS:
        media_type = "image"
        resolved_mime = UPLOAD_IMAGE_EXTS[ext]
    elif ext in UPLOAD_VIDEO_EXTS:
        media_type = "video"
        resolved_mime = UPLOAD_VIDEO_EXTS[ext]
    else:
        raise ValueError(
            "Unsupported media format. Upload PNG, JPG, WEBP images or MP4, MOV, WEBM videos."
        )

    out_dir = ADS_MEDIA_DIR / campaign.campaign_id
    out_dir.mkdir(parents=True, exist_ok=True)
    asset_id = str(uuid4())
    stored_file_name = f"{asset_id}{ext}"
    (out_dir / stored_file_name).write_bytes(data)

    width, height = RATIO_DIMENSIONS.get(aspect_ratio, (1080, 1080))
    clean_display = "".join(ch for ch in safe_name if ch.isalnum() or ch in (" ", ".", "_", "-"))[:80] or stored_file_name
    fallback_concept = campaign.concepts[0].concept_id if campaign.concepts else ""

    return GeneratedAdAsset(
        asset_id=asset_id,
        campaign_id=campaign.campaign_id,
        concept_id=concept_id or fallback_concept,
        media_type=media_type,  # type: ignore[arg-type]
        aspect_ratio=aspect_ratio,  # type: ignore[arg-type]
        platform_target=campaign.request.platforms,
        provider="user_upload",
        model="uploaded-media",
        mime_type=resolved_mime,
        file_name=stored_file_name,
        public_url=f"/api/v1/ads/media/{campaign.campaign_id}/{stored_file_name}",
        width=width,
        height=height,
        is_fallback_preview=False,
        status_note=f"Uploaded: {clean_display}",
    )

RATIO_DIMENSIONS: dict[str, tuple[int, int]] = {
    "1:1": (1080, 1080),
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "4:5": (1080, 1350),
}


def resolve_ads_media_file(campaign_id: str, file_name: str) -> Optional[Path]:
    """Safely resolve a stored ad creative file without path traversal."""
    if not campaign_id or not file_name:
        return None
    if "/" in file_name or "\\" in file_name or ".." in file_name:
        return None
    if "/" in campaign_id or "\\" in campaign_id or ".." in campaign_id:
        return None
    root = ADS_MEDIA_DIR.resolve()
    candidate = (root / campaign_id / file_name).resolve()
    if root not in candidate.parents or not candidate.is_file():
        return None
    return candidate


def _build_svg_ad_preview(
    *,
    brand_name: str,
    concept: AdConceptSpec,
    width: int,
    height: int,
    colors: list[str],
) -> bytes:
    """Create a crisp, high-contrast vector ad preview when binary image generation is unavailable."""
    bg = colors[0] if colors and colors[0].startswith("#") else "#0F172A"
    accent = colors[1] if len(colors) > 1 and colors[1].startswith("#") else "#4F46E5"
    fg = "#FFFFFF"
    headline = escape(concept.meta_headline or concept.title)[:42]
    hook = escape(concept.hook)[:85]
    promise = escape(concept.promise)[:110]
    cta = escape(concept.cta_text or "Learn More")[:24]
    brand = escape(brand_name)[:32]

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{bg}"/>
      <stop offset="100%" stop-color="#1E1B4B"/>
    </linearGradient>
  </defs>
  <rect width="{width}" height="{height}" fill="url(#g)"/>
  <circle cx="{int(width * 0.85)}" cy="{int(height * 0.18)}" r="{int(min(width, height) * 0.22)}" fill="{accent}" opacity="0.22"/>
  <rect x="{int(width * 0.07)}" y="{int(height * 0.08)}" width="{int(width * 0.86)}" height="{int(height * 0.84)}" rx="32" fill="rgba(255,255,255,0.06)" stroke="rgba(255,255,255,0.16)" stroke-width="2"/>
  <text x="{int(width * 0.12)}" y="{int(height * 0.18)}" fill="{accent}" font-family="system-ui, -apple-system, sans-serif" font-size="{int(min(width, height) * 0.032)}" font-weight="700" letter-spacing="2">{brand.upper()}</text>
  <text x="{int(width * 0.12)}" y="{int(height * 0.34)}" fill="{fg}" font-family="system-ui, -apple-system, sans-serif" font-size="{int(min(width, height) * 0.055)}" font-weight="800">{headline}</text>
  <foreignObject x="{int(width * 0.12)}" y="{int(height * 0.42)}" width="{int(width * 0.76)}" height="{int(height * 0.26)}">
    <div xmlns="http://www.w3.org/1999/xhtml" style="color:#CBD5E1;font-family:system-ui,sans-serif;font-size:{int(min(width, height) * 0.033)}px;line-height:1.45;">
      <div style="font-weight:600;color:#F8FAFC;margin-bottom:12px;">{hook}</div>
      <div>{promise}</div>
    </div>
  </foreignObject>
  <rect x="{int(width * 0.12)}" y="{int(height * 0.75)}" width="{int(width * 0.36)}" height="{int(height * 0.09)}" rx="18" fill="{accent}"/>
  <text x="{int(width * 0.30)}" y="{int(height * 0.808)}" text-anchor="middle" fill="#FFFFFF" font-family="system-ui, -apple-system, sans-serif" font-size="{int(min(width, height) * 0.032)}" font-weight="700">{cta}</text>
</svg>"""
    return svg.encode("utf-8")


async def generate_ad_creatives(
    *,
    campaign: AdCampaignWorkspace,
    concept: AdConceptSpec,
    media_type: str,
    aspect_ratio: str,
    settings: Settings,
) -> list[GeneratedAdAsset]:
    """Generate PNG ad images and/or MP4 ad videos for a concept using Gemini."""
    out_dir = ADS_MEDIA_DIR / campaign.campaign_id
    out_dir.mkdir(parents=True, exist_ok=True)
    width, height = RATIO_DIMENSIONS.get(aspect_ratio, (1080, 1080))
    created: list[GeneratedAdAsset] = []

    client: Optional[genai.Client] = None
    if settings.gemini_api_key:
        client = genai.Client(api_key=settings.gemini_api_key)

    platform_target = campaign.request.platforms

    if media_type in ("image", "both"):
        asset_id = str(uuid4())
        img_bytes: Optional[bytes] = None
        mime_type = "image/png"
        ext = "png"
        model_used = "gemini-3.1-flash-lite-image"
        provider_used = "gemini"
        is_fallback = False
        note = "Generated with Gemini Image API."

        if client is not None:
            try:
                prompt = (
                    f"{concept.image_prompt} Aspect ratio {aspect_ratio}. "
                    f"Brand style: {campaign.brand_dna.visual_style}."
                )
                interaction = await client.aio.interactions.create(
                    model=model_used,
                    input=prompt,
                    response_modalities=["IMAGE"],
                )
                if getattr(interaction, "output_image", None) and interaction.output_image.data:
                    raw_b64 = interaction.output_image.data
                    img_bytes = (
                        base64.b64decode(raw_b64)
                        if isinstance(raw_b64, str)
                        else bytes(raw_b64)
                    )
                    mime_type = interaction.output_image.mime_type or "image/png"
                    if "jpeg" in mime_type or "jpg" in mime_type:
                        ext = "jpg"
            except Exception as exc:
                logger.warning("Gemini image generation failed (%s); falling back to SVG preview.", exc)
                note = f"AI image model unavailable ({str(exc)[:140]}); generated vector ad preview."
        else:
            note = "GEMINI_API_KEY not configured; generated vector ad preview."

        if img_bytes is None:
            img_bytes = _build_svg_ad_preview(
                brand_name=campaign.request.business_name,
                concept=concept,
                width=width,
                height=height,
                colors=campaign.brand_dna.brand_colors,
            )
            mime_type = "image/svg+xml"
            ext = "svg"
            model_used = "svg-preview"
            provider_used = "svg_fallback"
            is_fallback = True

        file_name = f"{asset_id}.{ext}"
        (out_dir / file_name).write_bytes(img_bytes)
        created.append(
            GeneratedAdAsset(
                asset_id=asset_id,
                campaign_id=campaign.campaign_id,
                concept_id=concept.concept_id,
                media_type="image",
                aspect_ratio=aspect_ratio,
                platform_target=platform_target,
                provider=provider_used,
                model=model_used,
                mime_type=mime_type,
                file_name=file_name,
                public_url=f"/api/v1/ads/media/{campaign.campaign_id}/{file_name}",
                width=width,
                height=height,
                is_fallback_preview=is_fallback,
                status_note=note,
            )
        )

    if media_type in ("video", "both"):
        asset_id = str(uuid4())
        vid_bytes: Optional[bytes] = None
        model_used = "gemini-omni-1.2-flash"
        provider_used = "gemini"
        note = "Generated MP4 video ad with Gemini Omni Flash."
        is_fallback = False

        if client is not None:
            try:
                v_prompt = (
                    f"{concept.video_prompt} Aspect ratio {aspect_ratio}. "
                    f"Brand: {campaign.request.business_name}."
                )
                interaction = await client.aio.interactions.create(
                    model=model_used,
                    input=v_prompt,
                )
                if getattr(interaction, "output_video", None) and interaction.output_video.data:
                    raw_b64 = interaction.output_video.data
                    vid_bytes = (
                        base64.b64decode(raw_b64)
                        if isinstance(raw_b64, str)
                        else bytes(raw_b64)
                    )
            except Exception as exc:
                logger.warning("Gemini video generation failed (%s); keeping storyboard spec.", exc)
                note = f"AI video render unavailable ({str(exc)[:140]}); storyboard & script ready below."
        else:
            note = "GEMINI_API_KEY not configured; video storyboard & script ready below."

        if vid_bytes is not None:
            file_name = f"{asset_id}.mp4"
            (out_dir / file_name).write_bytes(vid_bytes)
            created.append(
                GeneratedAdAsset(
                    asset_id=asset_id,
                    campaign_id=campaign.campaign_id,
                    concept_id=concept.concept_id,
                    media_type="video",
                    aspect_ratio=aspect_ratio,
                    platform_target=platform_target,
                    provider=provider_used,
                    model=model_used,
                    mime_type="video/mp4",
                    file_name=file_name,
                    public_url=f"/api/v1/ads/media/{campaign.campaign_id}/{file_name}",
                    width=width,
                    height=height,
                    duration_seconds=6,
                    is_fallback_preview=False,
                    status_note=note,
                )
            )
        else:
            # Store storyboard SVG card so the user still has a visual video asset preview + exact status note
            svg_bytes = _build_svg_ad_preview(
                brand_name=f"{campaign.request.business_name} • VIDEO BRIEF",
                concept=concept,
                width=width,
                height=height,
                colors=campaign.brand_dna.brand_colors,
            )
            file_name = f"{asset_id}_storyboard.svg"
            (out_dir / file_name).write_bytes(svg_bytes)
            created.append(
                GeneratedAdAsset(
                    asset_id=asset_id,
                    campaign_id=campaign.campaign_id,
                    concept_id=concept.concept_id,
                    media_type="video",
                    aspect_ratio=aspect_ratio,
                    platform_target=platform_target,
                    provider="storyboard_preview",
                    model="storyboard",
                    mime_type="image/svg+xml",
                    file_name=file_name,
                    public_url=f"/api/v1/ads/media/{campaign.campaign_id}/{file_name}",
                    width=width,
                    height=height,
                    duration_seconds=6,
                    is_fallback_preview=True,
                    status_note=note,
                )
            )

    return created
