-- R10b: classify tickets with ai_classify (labels = the six SOP 01 issue codes)

CREATE OR REPLACE TABLE hop.genai.ticket_classified AS
SELECT
  cast(ticket_id AS STRING) AS ticket_id,
  ai_classify(
    description,
    array('KITCHEN_DELAY', 'WRONG_ITEM', 'RIDER_DELAY',
          'DAMAGED_IN_TRANSIT', 'CUSTOMER_UNAVAILABLE', 'OTHER')
  ) AS predicted_issue_code
FROM hop.raw.support_tickets;
