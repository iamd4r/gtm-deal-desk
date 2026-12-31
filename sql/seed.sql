-- Synthetic continuation of the Gulf Coast portfolio. Dates are ISO 8601.
INSERT INTO deals (id, account, amount, stage, close_date, next_step, last_activity, owner) VALUES
('D-101','Bayline Marine Fabrication',42000,'Discovery','2027-01-30','Confirm the business case','2026-12-20','Dar'),
('D-102','Fowl River Seafood',26500,'Proposal','2027-01-09','Book controller review','2026-11-24','Dar'),
('D-103','Magnolia Coast Senior Living',36800,'Validation','2027-02-05','Review migration steps','2026-12-18','Ivy'),
('D-104','Arrowhead Ship Repair',86400,'Proposal','2027-01-22','Confirm CFO availability','2026-11-15','Dar'),
('D-105','Gulfstream Freight',52200,'Negotiation','2027-01-12','Schedule security review','2026-12-06','Ivy'),
('D-106','Pecan Grove Farm Supply',14400,'Discovery','2027-03-01','Locate project sponsor',NULL,'Reed'),
('D-107','Eastern Shore Dental',18700,'Validation','2027-02-18','Recheck headcount','2026-12-10','Reed'),
('D-108','Tensaw Steel Works',63500,'Negotiation','2027-01-17','Review contract with counsel','2026-12-19','Dar'),
('D-109','Bayfront Auto Group',37800,'Validation','2027-03-12','Plan a technical demo','2026-12-03','Ivy'),
('D-110','Copper Oak Logistics',28900,'Discovery','2027-03-08','Map pay groups','2026-12-15','Reed'),
('D-111','Pine Coast Packaging',36000,'Closed Won','2026-09-15','Handoff','2026-09-15','Dar'),
('D-112','Redpoint Machine',28400,'Closed Lost','2026-10-01','Archive','2026-10-01','Ivy');

INSERT INTO contacts VALUES
('D-101','C11','Champion'),('D-101','C12','Evaluator'),
('D-102','C21','Champion'),
('D-103','C31','Champion'),('D-103','C32','Economic buyer'),
('D-104','C41','Evaluator'),
('D-105','C51','Economic buyer'),('D-105','C52','Champion'),
('D-107','C71','Economic buyer'),
('D-108','C81','Economic buyer'),('D-108','C82','Champion'),
('D-109','C91','Champion'),('D-109','C92','Evaluator'),
('D-110','C01','Economic buyer'),('D-110','C02','Evaluator');
