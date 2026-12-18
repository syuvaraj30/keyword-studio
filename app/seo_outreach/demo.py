"""Demo campaign generator for Satvi Enterprises (explicitly labeled DEMO / AI-ESTIMATED)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from app.seo_outreach.models import (
    AnchorStrategyItem,
    BacklinkCampaignProfile,
    BacklinkProspect,
    CompetitorIntelRecord,
    ContentAssetRecord,
    DataProvenanceTag,
    OutreachLifecycleStatus,
    OutreachPublishRecord,
    QualityRubricBreakdown,
    WebsiteQualityAssessment,
)
from app.seo_outreach.store import Stage3Store
from app.website_builder.media import build_theme_svg_data_uri
from app.website_builder.taste_skill import select_design_tokens


async def seed_satvi_enterprises_demo(
    *,
    store: Stage3Store,
    run_id: Optional[UUID] = None,
    website_id: Optional[UUID] = None,
    agency_id: str = "default-agency",
    client_id: str = "demo-satvi-client",
) -> BacklinkCampaignProfile:
    """Create a full Satvi Enterprises demonstration campaign across all Stage 3 modules."""
    now = datetime.now(timezone.utc)
    campaign = BacklinkCampaignProfile(
        agency_id=agency_id,
        client_id=client_id,
        run_id=run_id,
        website_id=website_id,
        is_demo=True,
        business_name="Satvi Enterprises",
        website_url="https://satvienterprises.example",
        business_category="Ethnic wear and clothing",
        business_description=(
            "[DEMO CLIENT] Satvi Enterprises is an ethnic wear clothing store offering silk, cotton, "
            "and festive handloom sarees for shoppers across India."
        ),
        products_services=[
            "Banarasi Silk Sarees",
            "Kanjivaram Festive Sarees",
            "Handloom Cotton Daily Sarees",
            "Bridal Saree Trousseau Sets",
        ],
        target_country="IN",
        target_keywords=[
            "Buy sarees online India",
            "handloom silk sarees online",
            "bridal saree collection India",
            "festive ethnic wear sarees",
        ],
        target_landing_pages=[
            "https://satvienterprises.example/",
            "https://satvienterprises.example/sarees",
            "https://satvienterprises.example/silk-sarees",
        ],
        competitors=["https://www.nalli.com", "https://www.kalkifashion.com"],
        seo_positioning_summary=(
            "[DEMO] Heritage-focused online saree destination in India prioritizing regional weaving craftsmanship and guided online shopping."
        ),
        ideal_publisher_types=[
            "Indian fashion & textile blogs",
            "Regional retail business directories",
            "Bridal & festive shopping guides",
            "Apparel & handloom supplier directories",
        ],
        value_angles_for_outreach=[
            "Regional weave identification & silk care guides",
            "Festive & wedding saree selection checklists",
            "Visual infographics comparing drape & fabric weights",
        ],
        data_origin=DataProvenanceTag.DEMO_AI_ESTIMATED,
        created_at=now,
        updated_at=now,
    )
    await store.save_campaign(campaign)

    # Prospects + 100-pt DEMO / AI-ESTIMATED Assessments
    prospect_specs = [
        (
            "IndiaMART Apparel Marketplace",
            "https://www.indiamart.com",
            "Business directories",
            "Leading Indian B2B & retail seller directory listing ethnic garment suppliers.",
            "Manual",
            OutreachLifecycleStatus.CONTENT_GENERATED,
            (23, 18, 13, 12, 8, 8, 5, 76, "2.5M+ visits/mo (DEMO estimate)"),
        ),
        (
            "Justdial Ethnic Wear Listings",
            "https://www.justdial.com",
            "Local directories",
            "National local business search portal across Indian cities.",
            "Manual",
            OutreachLifecycleStatus.QUALIFIED,
            (22, 17, 13, 11, 8, 8, 5, 74, "1.8M+ visits/mo (DEMO estimate)"),
        ),
        (
            "Indian Handloom & Fashion Journal",
            "https://medium.com",
            "Guest posting websites",
            "Editorial storytelling platform for Indian textile heritage and wardrobe guides.",
            "Email outreach",
            OutreachLifecycleStatus.READY_TO_PUBLISH,
            (24, 16, 12, 14, 9, 9, 5, 72, "400K+ visits/mo (DEMO estimate)"),
        ),
        (
            "Textile & Weaver Trade Association",
            "https://www.google.com/search?q=India+ethnic+wear+trade+association+directory",
            "Business associations",
            "Discovery query to identify registered Indian textile chamber directories.",
            "Manual",
            OutreachLifecycleStatus.QUALIFIED,
            (21, 14, 11, 11, 8, 9, 4, 52, "12K visits/mo (DEMO estimate)"),
        ),
        (
            "Bridal & Festive Wardrobe Blogs India",
            "https://www.google.com/search?q=Indian+wedding+saree+guide+%22write+for+us%22",
            "Industry blogs",
            "Targeted search query for wedding & festive ethnic wear editorial guest slots.",
            "Email outreach",
            OutreachLifecycleStatus.DISCOVERED,
            (20, 12, 10, 12, 7, 8, 4, 44, "25K visits/mo (DEMO estimate)"),
        ),
        (
            "LinkedIn Company & Showcase",
            "https://www.linkedin.com",
            "Social publishing platforms",
            "Official brand profile and long-form craft heritage articles.",
            "Manual",
            OutreachLifecycleStatus.READY_TO_PUBLISH,
            (18, 17, 13, 12, 8, 9, 5, 81, "Global network (DEMO estimate)"),
        ),
    ]

    prospects: list[BacklinkProspect] = []
    for name, url, cat, desc, method, status, rubric_vals in prospect_specs:
        rel, vis, auth, cont, edit, spam, idx_s, da, traf = rubric_vals
        total = rel + vis + auth + cont + edit + spam + idx_s
        p = BacklinkProspect(
            campaign_id=campaign.campaign_id,
            agency_id=agency_id,
            client_id=client_id,
            website_name=name,
            website_url=url,
            discovery_query=f"Satvi Enterprises {cat.lower()} India",
            opportunity_category=cat,
            description=desc,
            relevance_to_industry="Supports ethnic wear and saree buyer discovery in India.",
            suggested_backlink_type="Editorial / Profile Backlink",
            publishing_method=method,  # type: ignore[arg-type]
            reason_for_recommendation=f"[DEMO] High topical alignment for {cat}.",
            estimated_opportunity_score=total,
            discovery_source="DEMO_SAMPLE",
            discovered_verified=False,
            data_origin=DataProvenanceTag.DEMO_AI_ESTIMATED,
            status=status,
        )
        p.assessment = WebsiteQualityAssessment(
            prospect_id=p.prospect_id,
            campaign_id=campaign.campaign_id,
            is_demo_estimate=True,
            estimate_label="DEMO / AI-ESTIMATED",
            rubric=QualityRubricBreakdown(
                industry_relevance=rel,
                organic_visibility=vis,
                estimated_authority=auth,
                content_quality=cont,
                editorial_quality=edit,
                spam_risk=spam,
                indexability_indicators=idx_s,
            ),
            total_score=total,
            classification=(
                "High priority" if total >= 80 else "Potential" if total >= 60 else "Review required"
            ),
            estimated_domain_authority=da,
            estimated_monthly_traffic=traf,
            reasoning="[DEMO / AI-ESTIMATED] Scored using rubric for ethnic wear category fit and low spam indicators.",
            live_evidence_used=False,
            supporting_evidence="Demo sample dataset (no external crawl).",
        )
        prospects.append(p)
    await store.save_prospects(prospects)

    # Competitors
    comps = [
        CompetitorIntelRecord(
            campaign_id=campaign.campaign_id,
            agency_id=agency_id,
            client_id=client_id,
            competitor_url="https://www.nalli.com",
            competitor_name="Nalli",
            positioning_summary="[DEMO AI Suggestion] Heritage silk saree retailer positioned around regional weaves and wedding trousseau curation.",
            relevant_content_categories=["Bridal Silk Care", "Regional Weave Encyclopedias", "Festive Lookbooks"],
            backlink_opportunity_searches=['"silk saree" weaving guide India', '"best bridal saree stores" city guides'],
            shared_opportunity_suggestions=["Wedding magazine vendor directories", "Cultural craft heritage roundups"],
            recommended_client_actions=["Publish detailed weave comparison infographics for Satvi Enterprises."],
            data_origin=DataProvenanceTag.DEMO_AI_ESTIMATED,
        ),
        CompetitorIntelRecord(
            campaign_id=campaign.campaign_id,
            agency_id=agency_id,
            client_id=client_id,
            competitor_url="https://www.kalkifashion.com",
            competitor_name="KALKI Fashion",
            positioning_summary="[DEMO AI Suggestion] Occasion and bridal ethnic fashion brand active in influencer lookbooks and digital PR.",
            relevant_content_categories=["Festive Outfit Styling", "Seasonal Ethnic Trends", "Digital PR Features"],
            backlink_opportunity_searches=['"ethnic wear" festive styling guest post', '"saree lookbook" fashion blog India'],
            shared_opportunity_suggestions=["Lifestyle magazine shopping guides", "Visual Pinterest/editorial roundups"],
            recommended_client_actions=["Offer founder commentary & styling quotes for Indian festive season roundups."],
            data_origin=DataProvenanceTag.DEMO_AI_ESTIMATED,
        ),
    ]
    await store.save_competitors(comps)

    # Anchors across all 7 types
    anchor_defs = [
        ("Branded", "Satvi Enterprises", "https://satvienterprises.example/", 2),
        ("Brand + keyword", "Satvi Enterprises saree collection", "https://satvienterprises.example/sarees", 1),
        ("Exact-match", "Buy sarees online India", "https://satvienterprises.example/sarees", 1),
        ("Partial-match", "Online saree collection", "https://satvienterprises.example/silk-sarees", 1),
        ("Natural contextual", "Explore the collection", "https://satvienterprises.example/sarees", 1),
        ("Generic", "Visit website", "https://satvienterprises.example/", 0),
        ("Naked URL", "https://satvienterprises.example/", "https://satvienterprises.example/", 1),
    ]
    anchors = [
        AnchorStrategyItem(
            campaign_id=campaign.campaign_id,
            agency_id=agency_id,
            client_id=client_id,
            target_landing_page=lp,
            anchor_text=text,
            anchor_type=atype,
            keyword_focus="Buy sarees online India",
            rationale=f"[DEMO] Natural {atype.lower()} anchor for {lp}.",
            approved=True,
            usage_count=use_c,
            data_origin=DataProvenanceTag.DEMO_AI_ESTIMATED,
        )
        for atype, text, lp, use_c in anchor_defs
    ]
    await store.save_anchors(anchors)

    # Content Assets (Guest Article, Directory Listing, Infographic, Outreach Email)
    theme = select_design_tokens(
        business_name="Satvi Enterprises",
        business_description="Ethnic wear and saree retailer in India",
        services=["Banarasi Silk Sarees"],
    )
    svg = build_theme_svg_data_uri(
        theme=theme,
        label="Silk & Handloom Saree Guide",
        subtitle="Satvi Enterprises • India",
    )
    demo_assets = [
        ContentAssetRecord(
            campaign_id=campaign.campaign_id,
            prospect_id=prospects[2].prospect_id,
            agency_id=agency_id,
            client_id=client_id,
            website_name=prospects[2].website_name,
            content_format="Guest blog articles",
            headline="How to Choose Authentic Silk & Handloom Sarees for Indian Weddings",
            body_content=(
                "Selecting the right festive drape comes down to yarn weight, zari finish, and breathability across long celebrations.\n\n"
                "Shoppers comparing weaves can explore [Satvi Enterprises saree collection](https://satvienterprises.example/sarees) for curated silk and handloom cotton options across India."
            ),
            short_bio="Satvi Enterprises offers curated silk, cotton, and festive sarees for shoppers across India.",
            suggested_anchor_text="Satvi Enterprises saree collection",
            destination_url="https://satvienterprises.example/sarees",
            meta_description="Practical guide to choosing silk & cotton sarees for weddings in India.",
            image_prompt="Clean flatlay of woven silk and handloom saree textures in warm daylight.",
            image_caption="Handloom weave comparison guide by Satvi Enterprises.",
            alt_text="Silk and handloom saree fabric texture comparison",
            svg_data_uri=svg,
            publishing_instructions="Open Medium, sign in directly, format headings clearly, and add the contextual link.",
            quality_evaluation_notes="[DEMO] Grounded copy without unverified awards or stuffed keywords.",
            approved=True,
            data_origin=DataProvenanceTag.DEMO_AI_ESTIMATED,
        ),
        ContentAssetRecord(
            campaign_id=campaign.campaign_id,
            prospect_id=prospects[0].prospect_id,
            agency_id=agency_id,
            client_id=client_id,
            website_name=prospects[0].website_name,
            content_format="Business directory listings",
            headline="Satvi Enterprises — Ethnic Wear & Sarees Supplier Profile",
            body_content="Satvi Enterprises supplies Banarasi silk sarees, Kanjivaram festive drapes, and daily cotton handloom sarees across India.",
            short_bio="Online ethnic wear clothing store serving customers nationwide in India.",
            suggested_anchor_text="Satvi Enterprises",
            destination_url="https://satvienterprises.example/",
            meta_description="Official business directory profile for Satvi Enterprises.",
            image_prompt="Clean apparel catalog cover showcasing folded silk sarees.",
            image_caption="Satvi Enterprises directory profile visual.",
            alt_text="Satvi Enterprises saree catalog preview",
            svg_data_uri=svg,
            publishing_instructions="Log into your IndiaMART seller panel and update the official company website URL.",
            quality_evaluation_notes="[DEMO] Concise factual listing.",
            approved=True,
            data_origin=DataProvenanceTag.DEMO_AI_ESTIMATED,
        ),
        ContentAssetRecord(
            campaign_id=campaign.campaign_id,
            prospect_id=prospects[3].prospect_id,
            agency_id=agency_id,
            client_id=client_id,
            website_name=prospects[3].website_name,
            content_format="Infographic content",
            headline="Indian Saree Fabric Weight & Occasion Quick Reference Infographic",
            body_content="Visual reference chart comparing Kanjivaram silk, Banarasi brocade, and breathable handloom cotton care tips.",
            short_bio="Educational visual prepared by Satvi Enterprises.",
            suggested_anchor_text="Buy sarees online India",
            destination_url="https://satvienterprises.example/sarees",
            meta_description="Visual guide comparing Indian saree fabrics by occasion.",
            image_prompt="Editorial infographic illustrating 4 Indian saree weaves with fabric notes.",
            image_caption="Saree weave comparison visual for ethnic fashion readers.",
            alt_text="Indian saree fabric comparison infographic",
            svg_data_uri=svg,
            publishing_instructions="Export visual graphic and attach embed credit pointing to Satvi Enterprises.",
            quality_evaluation_notes="[DEMO] Clear visual education angle.",
            approved=True,
            data_origin=DataProvenanceTag.DEMO_AI_ESTIMATED,
        ),
    ]
    await store.save_content_assets(demo_assets)

    # Outreach records
    outreach_rows = [
        OutreachPublishRecord(
            campaign_id=campaign.campaign_id,
            prospect_id=prospects[2].prospect_id,
            asset_id=demo_assets[0].asset_id,
            agency_id=agency_id,
            client_id=client_id,
            website_name=prospects[2].website_name,
            website_url=prospects[2].website_url,
            opportunity_category=prospects[2].opportunity_category,
            target_url="https://satvienterprises.example/sarees",
            anchor_text="Satvi Enterprises saree collection",
            publishing_method="Email outreach",
            status=OutreachLifecycleStatus.READY_TO_PUBLISH,
            email_subject="Contributor article pitch: Authentic Silk & Handloom Saree Selection Guide",
            email_body="Hi Editorial Team,\n\nSharing a reader-focused silk and handloom selection guide from Satvi Enterprises...",
        ),
        OutreachPublishRecord(
            campaign_id=campaign.campaign_id,
            prospect_id=prospects[0].prospect_id,
            asset_id=demo_assets[1].asset_id,
            agency_id=agency_id,
            client_id=client_id,
            website_name=prospects[0].website_name,
            website_url=prospects[0].website_url,
            opportunity_category=prospects[0].opportunity_category,
            target_url="https://satvienterprises.example/",
            anchor_text="Satvi Enterprises",
            publishing_method="Manual",
            status=OutreachLifecycleStatus.CONTENT_GENERATED,
        ),
    ]
    await store.save_outreach_records(outreach_rows)

    return campaign
