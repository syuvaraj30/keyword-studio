# Stage 2 Website Builder Skills (`taste-skill` + `marketingskills` + `pagewell`)

CUSTOM_BUILDER combines three specialized skills inside `app/website_builder/`:

1. **`taste-skill` (`taste_skill.py`) — Visual Craft & Anti-Slop Copy**
   - Deterministic trade classification (`place`, `service`, `product`, `software`, `tech`) paired with curated palettes and Google Font pairings.
   - Equal container edges, quiet `2px` card hover lifts, semantic tables/accordions, zero purple gradient slop.
   - Lexicon check flagging AI cliché filler words (*elevate, unlock, seamless, bespoke, cutting-edge, robust*) and vague CTA labels (*"Learn more"*, *"Click here"*).

2. **`marketingskills` (`copywriting`, `cro`, `schema`, `site-architecture`)**
   - **5-Second Clarity & Three-Question Gate**: concrete visuals/nouns, falsifiable grounded claims, and swap-test specificity anchored to client city/region.
   - **CRO Hierarchy**: one primary above-the-fold action (`Browse Catalog` / `Call`), one logical secondary action (`Schedule a Consultation` / `Request a Consultation`), benefits-first section structure, one idea per section.
   - **Microdata Structured Data**: `LocalBusiness` and `BreadcrumbList` HTML5 Microdata accurately matching visible content.

3. **`pagewell` (`PAGEWELL.md`, `seo-geo-rules`, `title-ctr-rules`, `claim-check`, `internal-linking`, `llms.txt`)**
   - **Title CTR Discipline**: 35–60 char unique titles across indexable pages without generic placeholders (`Home`, `Overview`) or unsupported superlatives.
   - **Claim-Check QA**: flags unsupported `#1`, `guaranteed`, `100% satisfaction`, or ungrounded customer-count boasts.
   - **AI/GEO Answer Blocks & `llms.txt`**: concise factual answers (`what / who / how / FAQ`), plus `/sites/{website_id}/llms.txt` discovery index packaged in live hosting and ZIP exports.
   - **Internal Linking**: zero orphan pages via hub links (`/services` or `/shop`), visible breadcrumbs, and contextual related-page strips.
