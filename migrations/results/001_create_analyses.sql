CREATE TABLE analyses (
    id uuid PRIMARY KEY,
    analysis_type text NOT NULL,
    status text NOT NULL CHECK (status IN ('completed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    request jsonb NOT NULL,
    counts jsonb NOT NULL,
    warnings jsonb NOT NULL,
    result_schema_version text NOT NULL,
    artifact jsonb NOT NULL
);

CREATE INDEX analyses_created_at_idx ON analyses (created_at DESC);

CREATE TABLE analysis_groups (
    analysis_id uuid NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    group_id text NOT NULL,
    group_value text NOT NULL,
    label text NOT NULL,
    patient_count integer NOT NULL CHECK (patient_count >= 0),
    event_count integer NOT NULL CHECK (event_count >= 0),
    median_survival double precision,
    median_reached boolean NOT NULL,
    PRIMARY KEY (analysis_id, group_id)
);
