CREATE TABLE press_trials (
    id uuid PRIMARY KEY,
    name text NOT NULL UNIQUE,
    checksum char(64) NOT NULL,
    box_count integer NOT NULL CHECK (box_count BETWEEN 4 AND 5000),
    state text NOT NULL DEFAULT 'open' CHECK (state IN ('open','decided')),
    fallback boolean NOT NULL DEFAULT false,
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    decided_at timestamptz,
    CHECK ((state='decided') = (decided_at IS NOT NULL))
);
CREATE TABLE press_trial_boxes (
    trial_id uuid NOT NULL REFERENCES press_trials(id),
    box_id text NOT NULL,
    grp text NOT NULL CHECK (grp IN ('control','treatment')),
    accepted_version text CHECK (accepted_version IN ('old','new')),
    accepted_at timestamptz,
    first_scan_ok boolean,
    first_scan_at timestamptz,
    reprint boolean,
    receipt_at timestamptz,
    PRIMARY KEY (trial_id, box_id),
    CHECK ((accepted_version IS NULL) = (accepted_at IS NULL)),
    CHECK ((first_scan_ok IS NULL) = (first_scan_at IS NULL)),
    CHECK ((reprint IS NULL) = (receipt_at IS NULL)),
    CHECK (accepted_at IS NOT NULL OR (first_scan_at IS NULL AND receipt_at IS NULL))
);
CREATE TABLE press_trial_decisions (
    trial_id uuid PRIMARY KEY REFERENCES press_trials(id),
    decided_by uuid NOT NULL REFERENCES users(id),
    promote boolean NOT NULL,
    note text NOT NULL CHECK (char_length(note) BETWEEN 8 AND 600),
    basis jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
