ALTER TABLE erp_purchase_order
    ADD COLUMN IF NOT EXISTS open_qty DECIMAL(19,6)
        GENERATED ALWAYS AS (qty - actqty) VIRTUAL,
    ADD COLUMN IF NOT EXISTS is_in_transit INT
        GENERATED ALWAYS AS (
            CASE WHEN rowclosestatus_title = '正常'
                AND rowterminatestatus_title = '正常'
                AND qty > actqty
            THEN 1 ELSE 0 END
        ) VIRTUAL;
