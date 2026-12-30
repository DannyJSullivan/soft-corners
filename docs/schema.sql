-- Soft Corners, a sports card inventory app: the first design of the tables, kept for reference.
-- The real schema is the Django models and migrations in api/. Change those, not this file.
-- Postgres 18. Baseball first; nothing in the catalog tables is baseball-only.
-- Every table has a single-column key, because Django's admin cannot use composite primary keys.
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- unaccent() is only STABLE, so indexes need this IMMUTABLE wrapper.
CREATE FUNCTION norm(t text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT AS
$$ SELECT lower(public.unaccent('public.unaccent'::regdictionary, t)) $$;

------------------------------------------------------------------ people and teams
CREATE TABLE category (              -- baseball, football, pokemon ...
  id    smallint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  code  text NOT NULL UNIQUE,
  name  text NOT NULL,
  kind  text NOT NULL CHECK (kind IN ('sport', 'tcg'))
);

CREATE TABLE person (                -- one row per human being, across every set and sport
  id              bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  display_name    text NOT NULL,
  birth_date      date,
  first_year      smallint,          -- first and last pro season, used to rule out candidates
  last_year       smallint,
  disambiguation  text,              -- shown when names collide: "Athletics SS, b. 2002"
  merged_into_id  bigint REFERENCES person,   -- set when an admin merges a duplicate
  CHECK (merged_into_id <> id)
);
CREATE INDEX person_name_trgm ON person USING gin (norm(display_name) gin_trgm_ops);

CREATE TABLE person_alias (          -- every spelling we have confirmed for this person
  id         bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  person_id  bigint NOT NULL REFERENCES person ON DELETE CASCADE,
  alias      text NOT NULL,
  UNIQUE (person_id, alias)
);
CREATE INDEX person_alias_norm ON person_alias (norm(alias));

CREATE TABLE person_external_id (    -- the NatStat link lives here, not on person
  id           bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  -- NatStat's player id differs by service, so 'natstat:mlb' and 'natstat:milb' are separate sources.
  -- Its player "code" is the MLB ID ('mlbam'), which is the same in both and joins to other sources.
  source       text NOT NULL,        -- 'natstat:mlb', 'natstat:milb', 'mlbam', 'bbref', 'retro'
  external_id  text NOT NULL,
  person_id    bigint NOT NULL REFERENCES person ON DELETE CASCADE,
  verified_at  timestamptz,
  UNIQUE (source, external_id),
  UNIQUE (person_id, source)
);

CREATE TABLE franchise (             -- Expos and Nationals share one franchise
  id           bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  category_id  smallint NOT NULL REFERENCES category,
  name         text NOT NULL,
  UNIQUE (category_id, name)
);

CREATE TABLE franchise_external_id ( -- match teams on the source's id: NatStat calls team 45 both OAK and ATH
  id            bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  source        text NOT NULL,
  external_id   text NOT NULL,
  franchise_id  bigint NOT NULL REFERENCES franchise ON DELETE CASCADE,
  UNIQUE (source, external_id)
);

CREATE TABLE team (                  -- a team as it was named in a span of years
  id            bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  franchise_id  bigint NOT NULL REFERENCES franchise,
  name          text NOT NULL,
  first_year    smallint NOT NULL,
  last_year     smallint,            -- null = current
  UNIQUE (franchise_id, name, first_year)
);

CREATE TABLE person_team_season (    -- roster history: the evidence for matching names
  id         bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  person_id  bigint NOT NULL REFERENCES person ON DELETE CASCADE,
  team_id    bigint NOT NULL REFERENCES team,
  season     smallint NOT NULL,
  UNIQUE (person_id, team_id, season)
);
CREATE INDEX ON person_team_season (team_id, season);

------------------------------------------------------------------ catalog
CREATE TABLE manufacturer (
  id    bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  name  text NOT NULL UNIQUE
);

CREATE TABLE release (               -- a product: "2026 Topps Series 1 Baseball"
  id               bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  key              text NOT NULL UNIQUE,      -- stable slug: 2026-topps-series-1-baseball
  category_id      smallint NOT NULL REFERENCES category,
  manufacturer_id  bigint NOT NULL REFERENCES manufacturer,
  brand            text NOT NULL,
  name             text NOT NULL,
  year             smallint NOT NULL,
  season_label     text NOT NULL,             -- "2026", or "2025-26" for basketball and hockey
  released_on      date,
  status           text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published'))
);

CREATE TABLE card_set (              -- one checklist inside a release: base, insert, autograph ...
  id             bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  release_id     bigint NOT NULL REFERENCES release ON DELETE CASCADE,
  key            text NOT NULL,
  name           text NOT NULL,
  kind           text NOT NULL CHECK (kind IN ('base', 'insert', 'variation', 'autograph', 'relic', 'auto_relic')),
  parent_set_id  bigint REFERENCES card_set,  -- a variation set points at the set it varies
  UNIQUE (release_id, key),
  CHECK (kind <> 'variation' OR parent_set_id IS NOT NULL)
);

CREATE TABLE card (                  -- one design with one number. A variation is its own card.
  id                    bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  set_id                bigint NOT NULL REFERENCES card_set ON DELETE CASCADE,
  number                text NOT NULL,        -- text: "150", "T91-22", "CPA-SO", "NNO"
  number_sort           integer,
  title                 text,                 -- "NL Home Run Leaders"; null for plain player cards
  variation_label       text NOT NULL DEFAULT '',   -- '' = the regular card
  variation_of_card_id  bigint REFERENCES card,
  is_rookie             boolean NOT NULL DEFAULT false,
  has_autograph         boolean NOT NULL DEFAULT false,
  has_relic             boolean NOT NULL DEFAULT false,
  attributes            jsonb NOT NULL DEFAULT '{}',  -- the long tail, and TCG fields later
  UNIQUE (set_id, number, variation_label),
  UNIQUE (id, set_id),
  CHECK (variation_of_card_id <> id)
);
CREATE INDEX ON card (variation_of_card_id) WHERE variation_of_card_id IS NOT NULL;

CREATE TABLE card_person (           -- zero, one or many people on a card
  id            bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  card_id       bigint NOT NULL REFERENCES card ON DELETE CASCADE,
  position      smallint NOT NULL,            -- order printed on the card
  person_id     bigint NOT NULL REFERENCES person,
  printed_name  text NOT NULL,                -- exactly as the checklist had it
  signed        boolean NOT NULL DEFAULT false,
  UNIQUE (card_id, position),
  UNIQUE (card_id, person_id)
);
CREATE INDEX ON card_person (person_id);

CREATE TABLE card_team (             -- zero, one or many teams on a card
  id         bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  card_id    bigint NOT NULL REFERENCES card ON DELETE CASCADE,
  team_id    bigint NOT NULL REFERENCES team,
  person_id  bigint,                          -- which player it goes with; null on a team card
  UNIQUE NULLS NOT DISTINCT (card_id, team_id, person_id),
  FOREIGN KEY (card_id, person_id) REFERENCES card_person (card_id, person_id)
);
CREATE INDEX ON card_team (team_id);

CREATE TABLE parallel (              -- a finish, defined once per set. "Base" is a row too.
  id           bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  set_id       bigint NOT NULL REFERENCES card_set ON DELETE CASCADE,
  name         text NOT NULL,                 -- "Gold Rainbow Foil"
  finish       text,                          -- "Rainbow Foil": groups the family
  color        text,                          -- "Gold": lets you search a color in any set
  print_run    integer CHECK (print_run > 0), -- null = not numbered
  found_in     text[] NOT NULL DEFAULT '{}',  -- {hobby,jumbo}
  is_base      boolean NOT NULL DEFAULT false,
  sort_order   integer NOT NULL DEFAULT 0,
  UNIQUE (set_id, name),
  UNIQUE (id, set_id)
);
CREATE UNIQUE INDEX one_base_parallel_per_set ON parallel (set_id) WHERE is_base;

CREATE TABLE card_variant (          -- card x parallel: the thing you own, price and list
  id           bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  card_id      bigint NOT NULL,
  parallel_id  bigint NOT NULL,
  set_id       bigint NOT NULL,               -- the two keys below keep card and parallel in one set
  print_run    integer CHECK (print_run > 0), -- only when it differs from the parallel's
  UNIQUE (card_id, parallel_id),
  FOREIGN KEY (card_id, set_id)     REFERENCES card (id, set_id) ON DELETE CASCADE,
  FOREIGN KEY (parallel_id, set_id) REFERENCES parallel (id, set_id)
);
CREATE INDEX ON card_variant (parallel_id);

------------------------------------------------------------------ admin import
CREATE TABLE import_batch (
  id           bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  release_id   bigint NOT NULL REFERENCES release,
  source_name  text NOT NULL,
  source_url   text,
  source_text  text NOT NULL,                 -- the page or PDF text as copied, never edited
  sheet        text NOT NULL,                 -- the set sheet made from it: what gets checked and published
  sheet_sha256 text NOT NULL,
  status       text NOT NULL DEFAULT 'parsed' CHECK (status IN ('parsed', 'in_review', 'published', 'discarded')),
  created_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (release_id, sheet_sha256)           -- the same sheet cannot be loaded twice
);

CREATE TABLE import_row (
  id        bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  batch_id  bigint NOT NULL REFERENCES import_batch ON DELETE CASCADE,
  line_no   integer NOT NULL,
  raw       text NOT NULL,                    -- never edited, so parsing can be redone
  parsed    jsonb,
  problem   text,
  card_id   bigint REFERENCES card,           -- filled in when published
  UNIQUE (batch_id, line_no)
);

CREATE TABLE import_name (           -- one row per distinct name + team in the file, not per card
  id            bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  batch_id      bigint NOT NULL REFERENCES import_batch ON DELETE CASCADE,
  printed_name  text NOT NULL,
  printed_team  text NOT NULL DEFAULT '',
  candidates    jsonb NOT NULL DEFAULT '[]',  -- [{person_id, evidence, on_team}]
  person_id     bigint REFERENCES person,
  decision      text NOT NULL DEFAULT 'pending' CHECK (decision IN ('pending', 'auto', 'confirmed', 'created')),
  UNIQUE (batch_id, printed_name, printed_team),
  CHECK ((decision = 'pending') = (person_id IS NULL))
);

------------------------------------------------------------------ users and inventory
CREATE TABLE app_user (              -- becomes Django's custom user model, which adds login fields
  id          bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  email       text NOT NULL UNIQUE,
  role        text NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'admin')),
  currency    char(3) NOT NULL DEFAULT 'USD',
  preferences jsonb NOT NULL DEFAULT '{}',    -- theme, whether grading fees count in cost, and the columns picked for desktop and phone
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE inventory (
  id          bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  user_id     bigint NOT NULL REFERENCES app_user ON DELETE CASCADE,
  name        text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, name),
  UNIQUE (id, user_id)
);

CREATE TABLE grader (                -- grading companies. A catalog migration fills this table and the next
  id             smallint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  code           text NOT NULL UNIQUE,        -- PSA, BGS, SGC, CGC, TAG
  name           text NOT NULL,
  cert_url       text CHECK (cert_url LIKE 'https://%{cert}%'),   -- one slab's page; null = the site has no direct link
  cert_page_url  text NOT NULL,               -- the lookup page, where the number is typed in
  sort_order     smallint NOT NULL DEFAULT 0
);
CREATE TABLE grader_grade (          -- every grade a company gives. The list users pick from
  id          smallint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  grader_id   smallint NOT NULL REFERENCES grader,
  code        text NOT NULL UNIQUE,           -- 'psa-10', 'bgs-10-black'
  grade       numeric(3,1) CHECK (grade BETWEEN 1 AND 10),   -- null = authentic, with no number
  label       text NOT NULL,                  -- '10', '10 Black Label', 'Authentic'
  sort_order  smallint NOT NULL,              -- best first
  UNIQUE (grader_id, label)
);

CREATE TABLE purchase (              -- one time you paid: a single card, a lot or a box
  id            bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  user_id       bigint NOT NULL REFERENCES app_user ON DELETE CASCADE,
  purchased_on  date,
  source        text,                         -- 'eBay', 'card show'
  total_cost    numeric(12,2) CHECK (total_cost >= 0),   -- everything paid, with tax and shipping
  notes         text,
  created_at    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, user_id)
);

CREATE TABLE inventory_item (        -- one row per physical card. Everything optional but the card.
  id                bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  user_id           bigint NOT NULL,
  inventory_id      bigint NOT NULL,
  variant_id        bigint REFERENCES card_variant,   -- no cascade: a catalog edit can never delete a user's card
  custom_name       text,                     -- for a card the catalog does not have yet
  serial_number     integer CHECK (serial_number > 0),   -- the 23 in 23/50
  sku               text,
  condition         text CHECK (condition IN ('near_mint', 'excellent', 'very_good', 'poor')),
  grade_id          smallint REFERENCES grader_grade,    -- null = raw. The company comes from the grade
  cert_number       text,                     -- the number on the slab
  grading_cost      numeric(12,2) CHECK (grading_cost >= 0),   -- each user chooses whether this counts in cost
  purchase_id       bigint,                   -- the date and seller are on the purchase
  purchase_price    numeric(12,2) CHECK (purchase_price >= 0),   -- this card's share of it
  sold_on           date,
  sold_price        numeric(12,2) CHECK (sold_price >= 0),
  selling_costs     numeric(12,2) CHECK (selling_costs >= 0),   -- fees and shipping
  value_override    numeric(12,2) CHECK (value_override >= 0),
  storage_location  text,
  notes             text,
  created_at        timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (inventory_id, user_id) REFERENCES inventory (id, user_id) ON DELETE CASCADE,
  FOREIGN KEY (purchase_id, user_id) REFERENCES purchase (id, user_id) ON DELETE SET NULL (purchase_id),
  CHECK (variant_id IS NOT NULL OR custom_name IS NOT NULL),
  CHECK (grade_id IS NOT NULL OR cert_number IS NULL),
  CHECK (grade_id IS NULL OR condition IS NULL)       -- graded or raw, not both
);
CREATE INDEX ON inventory_item (inventory_id) WHERE sold_on IS NULL;
CREATE INDEX ON inventory_item (variant_id);
CREATE INDEX ON inventory_item (purchase_id);
CREATE UNIQUE INDEX one_sku_per_user ON inventory_item (user_id, sku) WHERE sku IS NOT NULL;

CREATE TABLE item_photo (
  id           bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  item_id      bigint NOT NULL REFERENCES inventory_item ON DELETE CASCADE,
  side         text NOT NULL CHECK (side IN ('front', 'back', 'other')),
  storage_key  text NOT NULL,
  sort_order   smallint NOT NULL DEFAULT 0
);

------------------------------------------------------------------ prices
CREATE TABLE price_source (
  id              smallint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  code            text NOT NULL UNIQUE,       -- 'manual', 'sportscardspro' ...
  public_display  boolean NOT NULL DEFAULT false,   -- does its license let other users see it?
  must_purge      boolean NOT NULL DEFAULT false    -- must we delete it if we stop paying?
);

CREATE TABLE variant_external_id (
  id           bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  source_id    smallint NOT NULL REFERENCES price_source,
  external_id  text NOT NULL,
  variant_id   bigint NOT NULL REFERENCES card_variant ON DELETE CASCADE,
  UNIQUE (source_id, external_id),
  UNIQUE (variant_id, source_id)
);

CREATE TABLE price_point (           -- append-only: one price per card, grade, source and day
  id            bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  variant_id    bigint NOT NULL REFERENCES card_variant,
  grade_id      smallint REFERENCES grader_grade,   -- null = raw
  source_id     smallint NOT NULL REFERENCES price_source,
  as_of         date NOT NULL,
  price         numeric(12,2) NOT NULL CHECK (price >= 0),
  currency      char(3) NOT NULL DEFAULT 'USD',
  sample_size   integer,                      -- number of sales behind it, when the source says
  source_url    text,                         -- the sale a user looked up and typed in
  owner_id      bigint REFERENCES app_user ON DELETE CASCADE,   -- set = private to that user
  UNIQUE NULLS NOT DISTINCT (variant_id, grade_id, source_id, as_of, owner_id)
);

CREATE TABLE inventory_value (       -- nightly snapshot, for the value-over-time chart
  id              bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  inventory_id    bigint NOT NULL REFERENCES inventory ON DELETE CASCADE,
  as_of           date NOT NULL,
  market_value    numeric(14,2) NOT NULL,
  cost_basis      numeric(14,2) NOT NULL,
  priced_items    integer NOT NULL,
  unpriced_items  integer NOT NULL,           -- shown beside the total, so gaps are visible
  UNIQUE (inventory_id, as_of)
);

------------------------------------------------------------------ player performance
CREATE TABLE raw_file (              -- an original response from a data source, kept compressed in file storage.
                                     -- stat_line can be rebuilt from these without downloading again
  id           bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  source       text NOT NULL,                 -- 'natstat'
  kind         text NOT NULL,                 -- 'games' or 'pitches'
  source_key   text NOT NULL,                 -- what was asked for, such as 'mlb/2026-06-14'
  storage_key  text NOT NULL,                 -- where the file is in file storage
  sha256       text NOT NULL,                 -- the same response fetched twice is stored once
  fetched_at   timestamptz NOT NULL DEFAULT now(),
  processed_at timestamptz,                   -- null = still to be turned into stat rows
  UNIQUE (source, kind, source_key, sha256)
);

CREATE TABLE stat_line (             -- one player, one game, one role (a hitter who also pitches has two rows)
  id          bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  person_id   bigint NOT NULL REFERENCES person,
  source      text NOT NULL,                  -- 'natstat:mlb'
  game_id     text NOT NULL,
  played_on   date NOT NULL,
  level       text NOT NULL,                  -- 'MLB', 'AAA' ...
  team_id     bigint REFERENCES team,
  role        text NOT NULL,                  -- 'batting' or 'pitching'
  perf_score  numeric(6,2),                   -- NatStat's own game score, when the endpoint includes it
  stats       jsonb NOT NULL,                 -- counts as numbers; innings "0.2" stored as outs (2)
  swings      jsonb,                          -- from NatStat pitchfx: ZP, ZS and ZC are the pitches, swings and contact in
                                              -- the zone, and OP, OS and OC those outside it. null = not counted.
                                              -- Swings from the result code and the zone from the pitch location,
                                              -- not from swung_at or strike_zone.zone (see the design doc)
  UNIQUE (source, game_id, person_id, role)
);
CREATE INDEX ON stat_line (person_id, played_on DESC);

CREATE TABLE stat_season (           -- one player, season, level, team and role: what the player page shows
  id          bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  person_id   bigint NOT NULL REFERENCES person,
  source      text NOT NULL,                  -- 'natstat' = added up from stat_line every night, 'retrosheet' = MLB seasons since 1895
  season      smallint NOT NULL,
  level       text NOT NULL,                  -- 'MLB', 'AAA', 'AA', 'A+', 'A', 'ROK'
  team_id     bigint REFERENCES team,
  role        text NOT NULL CHECK (role IN ('batting', 'pitching')),
  games       integer NOT NULL,
  stats       jsonb NOT NULL,                 -- counts only. Rates such as OPS and ERA are worked out when shown.
                                              -- The swings of stat_line are among them.
                                              -- "partial" lists the counts that some of the games lack
  UNIQUE NULLS NOT DISTINCT (person_id, source, season, level, team_id, role)
);

CREATE TABLE player_signal (         -- nightly result, with its inputs kept so it can be explained
  id             bigint PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
  person_id       bigint NOT NULL REFERENCES person,
  as_of           date NOT NULL,
  model_version   text NOT NULL,
  form_score      numeric(6,3) NOT NULL,      -- recent play against the player's own baseline
  price_score     numeric(6,3) NOT NULL,      -- recent card price move against the market
  signal          numeric(6,3) GENERATED ALWAYS AS (form_score - price_score) STORED,
  inputs          jsonb NOT NULL,
  UNIQUE (person_id, as_of, model_version)
);

------------------------------------------------------------------ search
CREATE TABLE card_search (           -- one flat row per card, rebuilt when its card changes
  card_id      bigint PRIMARY KEY REFERENCES card ON DELETE CASCADE,
  category_id  smallint NOT NULL,
  release_id   bigint NOT NULL,
  year         smallint NOT NULL,
  number       text NOT NULL,
  doc          text NOT NULL,                 -- norm(year brand release set title players teams number)
  tsv          tsvector GENERATED ALWAYS AS (to_tsvector('simple', doc)) STORED
);
CREATE INDEX card_search_tsv  ON card_search USING gin (tsv);
CREATE INDEX card_search_trgm ON card_search USING gin (doc gin_trgm_ops);
CREATE INDEX ON card_search (release_id);
