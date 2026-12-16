# Taste Skill — Stage 2 Website Builder Spec

Integrated from `taste-skill` (`design-taste-frontend`) into `CUSTOM_BUILDER` to ensure every generated client site looks like a purpose-built, trade-matched website rather than generic AI-generated boilerplate.

## 1. Trade-First Design Tokens (No Generic Purple Slop)
- Every build deterministically matches the Stage 0 business profile (`business_name`, `business_description`, `services`) to a **site kind** (`place`, `service`, `product`, `software`, `tech`) and **trade palette + typography pairing** from `taste_skill.py`:
  - **Interior / Architecture / Design Studios** (`studio`): warm architectural paper ground (`warm-paper-walnut` / `limewash-ochre`), crisp walnut or olive ink, `Instrument Serif` display + `Instrument Sans` body.
  - **Clinics / Healthcare / Wellness** (`clinic` / `wellness`): calm clinical slate/paper (`cool-white-slate` / `teal-on-paper`), `Hanken Grotesk` or `Red Hat Display`.
  - **Food / Hospitality / Bakeries / Cafes** (`cafe` / `bakery` / `restaurant`): tactile paper/flour grounds (`flour-terracotta` / `olive-on-bone`), `Fraunces` + `Figtree`.
  - **Trades / Hardware / Construction / Auto** (`workshop` / `hardware`): sturdy industrial off-white (`steel-orange` / `stone-blueprint`), `Albert Sans` or `Work Sans`.
  - **Law / Finance / Advisory** (`law`): quiet editorial stone (`three-stones`), `Newsreader` + `Hanken Grotesk`.
  - **SaaS / Devtools / AI Software** (`saas` / `devtool` / `ai`): high-clarity light or dark engineered systems (`white-link-blue` / `cool-grey-cobalt` / `blue-black-cornflower`), `Geist` or `IBM Plex Sans`.

## 2. Layout & CSS Discipline
- Equal left/right edges inside one shared container (`max-width: 1120px`, clean `24px` gutter).
- Restrained motion: quiet `2px` card hover lift and crisp border/button transitions; never bouncy keyframes.
- Responsive multi-column `.grid` (`repeat(auto-fit, minmax(260px, 1fr))`), clean comparison/scope `<table>` support, and accessible `<details>/<summary>` FAQ accordions.
- Pure CSS mobile menu (`<details class="mobile-nav">`) and deterministic JSON-LD structured data (`LocalBusiness` / `WebPage`).

## 3. Plain-Spoken Anti-Slop Copy Rules
- **Category-first H1s (2–8 words):** Name what the business actually does and where (`Interior Design Studio in Coimbatore`, not `"Where Spaces Come Alive"`).
- **Grounded facts only:** Never invent customer counts, star ratings, testimonials, awards, street numbers, emails, or press logos. Display the exact `client_phone` and `location_city_region` supplied in Stage 0.
- **Zero AI cliché words:** Never use *elevate, unlock, unleash, seamless, effortless, bespoke, cutting-edge, revolutionary, world-class, holistic, robust, synergy, tapestry, paramount, delve, transform your*.
- **Verb + Object buttons:** Use real action labels (`Request a Quote`, `Book a Consultation`, `Call +91-...`, `View Kitchen Design`); never `"Learn more"`, `"Read more"`, `"Discover"`, `"Explore"`, or `"Click here"`.
- **Restraint:** No exclamation marks in body copy, no fake `"As an AI..."` boilerplate, crisp 1–3 sentence blocks per card.
