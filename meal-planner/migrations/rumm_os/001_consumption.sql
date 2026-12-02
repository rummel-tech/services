CREATE TABLE IF NOT EXISTS nutrition_consumption_events (
    id UUID PRIMARY KEY,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    meal_type TEXT NOT NULL CHECK (
        meal_type IN (
            'breakfast', 'lunch', 'dinner', 'snack'
        )
    ),
    calories INTEGER CHECK (calories >= 0),
    protein_g NUMERIC CHECK (protein_g >= 0),
    carbs_g NUMERIC CHECK (carbs_g >= 0),
    fat_g NUMERIC CHECK (fat_g >= 0),
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_consumption_owner_time
ON nutrition_consumption_events (
    user_id, consumed_at DESC
);
