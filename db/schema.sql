CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE IF NOT EXISTS products (
    product_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    barcode VARCHAR(32) UNIQUE,
    brand_name VARCHAR(255),
    product_name VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS label_versions (
    label_version_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    product_id UUID REFERENCES products(product_id) ON DELETE SET NULL,
    source_type VARCHAR(32) NOT NULL CHECK (source_type IN ('OFF_API', 'MANUAL_PASTE', 'CURATED_SAMPLE')),
    language VARCHAR(16) NOT NULL CHECK (language IN ('HE', 'EN', 'MIXED', 'UNKNOWN')),
    raw_text TEXT NOT NULL DEFAULT '',
    completeness_status VARCHAR(32) NOT NULL CHECK (
        completeness_status IN ('VALID_HE', 'VALID_EN', 'PARTIAL_TEXT', 'MISSING_INGREDIENTS', 'BARCODE_NOT_FOUND')
    ),
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS allergens (
    allergen_id SERIAL PRIMARY KEY,
    code VARCHAR(32) UNIQUE NOT NULL CHECK (code IN ('MILK', 'PEANUT', 'SESAME')),
    name_he VARCHAR(100) NOT NULL,
    name_en VARCHAR(100) NOT NULL
);

CREATE TABLE IF NOT EXISTS allergen_synonyms (
    synonym_id SERIAL PRIMARY KEY,
    allergen_id INT NOT NULL REFERENCES allergens(allergen_id) ON DELETE CASCADE,
    term VARCHAR(200) NOT NULL,
    normalized_term VARCHAR(200) NOT NULL,
    language VARCHAR(16) NOT NULL CHECK (language IN ('HE', 'EN')),
    term_type VARCHAR(32) NOT NULL CHECK (term_type IN ('DIRECT', 'DERIVATIVE', 'AMBIGUOUS')),
    context_rule VARCHAR(100),
    mapping_source VARCHAR(100),
    dictionary_version VARCHAR(32) NOT NULL DEFAULT 'v0.1'
);

CREATE TABLE IF NOT EXISTS analysis_runs (
    run_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    label_version_id UUID NOT NULL REFERENCES label_versions(label_version_id) ON DELETE CASCADE,
    selected_allergens JSONB NOT NULL,
    engine_version VARCHAR(32) NOT NULL,
    dictionary_version VARCHAR(32) NOT NULL,
    overall_status VARCHAR(32) NOT NULL CHECK (
        overall_status IN ('EVIDENCE_FOUND', 'NO_MENTION_IN_CHECKED_TEXT', 'INSUFFICIENT_DATA')
    ),
    executed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analysis_findings (
    finding_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    run_id UUID NOT NULL REFERENCES analysis_runs(run_id) ON DELETE CASCADE,
    allergen_id INT NOT NULL REFERENCES allergens(allergen_id),
    synonym_id INT REFERENCES allergen_synonyms(synonym_id) ON DELETE SET NULL,
    evidence_type VARCHAR(32) NOT NULL CHECK (
        evidence_type IN ('DIRECT_INGREDIENT', 'DERIVATIVE_INGREDIENT', 'CONTAINS_STATEMENT', 'TRACES_WARNING', 'AMBIGUOUS_TERM')
    ),
    matched_snippet TEXT NOT NULL,
    rule_applied VARCHAR(100)
);

INSERT INTO allergens (code, name_he, name_en) VALUES
    ('MILK', 'חלב', 'Milk'),
    ('PEANUT', 'בוטנים', 'Peanut'),
    ('SESAME', 'שומשום', 'Sesame')
ON CONFLICT (code) DO NOTHING;

INSERT INTO allergen_synonyms (allergen_id, term, normalized_term, language, term_type, context_rule, mapping_source, dictionary_version)
SELECT allergen_id, 'קזאינט', 'קזאינט', 'HE', 'DERIVATIVE', 'ingredient_or_contains', 'FoodAllergenRef', 'v0.1'
FROM allergens WHERE code = 'MILK'
UNION ALL
SELECT allergen_id, 'מי גבינה', 'מי גבינה', 'HE', 'DERIVATIVE', 'ingredient_or_contains', 'FoodAllergenRef', 'v0.1'
FROM allergens WHERE code = 'MILK'
UNION ALL
SELECT allergen_id, 'whey', 'whey', 'EN', 'DERIVATIVE', 'ingredient_or_contains', 'FoodAllergenRef', 'v0.1'
FROM allergens WHERE code = 'MILK'
UNION ALL
SELECT allergen_id, 'טחינה', 'טחינה', 'HE', 'DERIVATIVE', 'ingredient_or_contains', 'FoodAllergenRef', 'v0.1'
FROM allergens WHERE code = 'SESAME';

SELECT code, name_he, name_en FROM allergens ORDER BY allergen_id;
SELECT term, language, term_type FROM allergen_synonyms;

DELETE FROM allergen_synonyms a
USING allergen_synonyms b
WHERE a.synonym_id > b.synonym_id
  AND a.allergen_id = b.allergen_id
  AND LOWER(a.normalized_term) = LOWER(b.normalized_term)
  AND a.language = b.language;