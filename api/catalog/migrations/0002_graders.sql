-- Grading companies and the grades each one gives. 0002_graders.py runs this file.
-- It is part of a migration, so change grades later with a new migration, not here.
-- SGC has no direct link to a slab, so its cert_url is null.
-- BVG is Beckett's label for vintage cards. Its slabs are looked up separately from BGS.

INSERT INTO grader(code,name,cert_url,cert_page_url,sort_order) VALUES('PSA','PSA','https://www.psacard.com/cert/{cert}/psa','https://www.psacard.com/cert',1);

INSERT INTO grader_grade(grader_id,code,grade,label,sort_order)
SELECT g.id, v.code, v.grade, v.label, v.n FROM grader g, (VALUES
  ('psa-10', 10, '10', 1),
  ('psa-9', 9, '9', 2),
  ('psa-8.5', 8.5, '8.5', 3),
  ('psa-8', 8, '8', 4),
  ('psa-7.5', 7.5, '7.5', 5),
  ('psa-7', 7, '7', 6),
  ('psa-6.5', 6.5, '6.5', 7),
  ('psa-6', 6, '6', 8),
  ('psa-5.5', 5.5, '5.5', 9),
  ('psa-5', 5, '5', 10),
  ('psa-4.5', 4.5, '4.5', 11),
  ('psa-4', 4, '4', 12),
  ('psa-3.5', 3.5, '3.5', 13),
  ('psa-3', 3, '3', 14),
  ('psa-2.5', 2.5, '2.5', 15),
  ('psa-2', 2, '2', 16),
  ('psa-1.5', 1.5, '1.5', 17),
  ('psa-1', 1, '1', 18),
  ('psa-auth', NULL::numeric, 'Authentic', 19),
  ('psa-altered', NULL::numeric, 'Authentic Altered', 20)
) v(code,grade,label,n) WHERE g.code = 'PSA';

INSERT INTO grader(code,name,cert_url,cert_page_url,sort_order) VALUES('BGS','Beckett','https://www.beckett.com/grading/card-lookup?item_type=BGS&item_id={cert}','https://www.beckett.com/grading/card-lookup',2);

INSERT INTO grader_grade(grader_id,code,grade,label,sort_order)
SELECT g.id, v.code, v.grade, v.label, v.n FROM grader g, (VALUES
  ('bgs-10-black', 10, '10 Black Label', 1),
  ('bgs-10-pristine', 10, '10 Pristine', 2),
  ('bgs-9.5', 9.5, '9.5', 3),
  ('bgs-9', 9, '9', 4),
  ('bgs-8.5', 8.5, '8.5', 5),
  ('bgs-8', 8, '8', 6),
  ('bgs-7.5', 7.5, '7.5', 7),
  ('bgs-7', 7, '7', 8),
  ('bgs-6.5', 6.5, '6.5', 9),
  ('bgs-6', 6, '6', 10),
  ('bgs-5.5', 5.5, '5.5', 11),
  ('bgs-5', 5, '5', 12),
  ('bgs-4.5', 4.5, '4.5', 13),
  ('bgs-4', 4, '4', 14),
  ('bgs-3.5', 3.5, '3.5', 15),
  ('bgs-3', 3, '3', 16),
  ('bgs-2.5', 2.5, '2.5', 17),
  ('bgs-2', 2, '2', 18),
  ('bgs-1.5', 1.5, '1.5', 19),
  ('bgs-1', 1, '1', 20),
  ('bgs-auth', NULL::numeric, 'Authentic', 21)
) v(code,grade,label,n) WHERE g.code = 'BGS';

INSERT INTO grader(code,name,cert_url,cert_page_url,sort_order) VALUES('BVG','Beckett Vintage','https://www.beckett.com/grading/card-lookup?item_type=BVG&item_id={cert}','https://www.beckett.com/grading/card-lookup',3);

INSERT INTO grader_grade(grader_id,code,grade,label,sort_order)
SELECT g.id, v.code, v.grade, v.label, v.n FROM grader g, (VALUES
  ('bvg-10-black', 10, '10 Black Label', 1),
  ('bvg-10-pristine', 10, '10 Pristine', 2),
  ('bvg-9.5', 9.5, '9.5', 3),
  ('bvg-9', 9, '9', 4),
  ('bvg-8.5', 8.5, '8.5', 5),
  ('bvg-8', 8, '8', 6),
  ('bvg-7.5', 7.5, '7.5', 7),
  ('bvg-7', 7, '7', 8),
  ('bvg-6.5', 6.5, '6.5', 9),
  ('bvg-6', 6, '6', 10),
  ('bvg-5.5', 5.5, '5.5', 11),
  ('bvg-5', 5, '5', 12),
  ('bvg-4.5', 4.5, '4.5', 13),
  ('bvg-4', 4, '4', 14),
  ('bvg-3.5', 3.5, '3.5', 15),
  ('bvg-3', 3, '3', 16),
  ('bvg-2.5', 2.5, '2.5', 17),
  ('bvg-2', 2, '2', 18),
  ('bvg-1.5', 1.5, '1.5', 19),
  ('bvg-1', 1, '1', 20),
  ('bvg-auth', NULL::numeric, 'Authentic', 21)
) v(code,grade,label,n) WHERE g.code = 'BVG';

INSERT INTO grader(code,name,cert_url,cert_page_url,sort_order) VALUES('SGC','SGC',NULL,'https://www.gosgc.com/cert-code-lookup',4);

INSERT INTO grader_grade(grader_id,code,grade,label,sort_order)
SELECT g.id, v.code, v.grade, v.label, v.n FROM grader g, (VALUES
  ('sgc-10-pristine', 10, '10 Pristine', 1),
  ('sgc-10', 10, '10', 2),
  ('sgc-9.5', 9.5, '9.5', 3),
  ('sgc-9', 9, '9', 4),
  ('sgc-8.5', 8.5, '8.5', 5),
  ('sgc-8', 8, '8', 6),
  ('sgc-7.5', 7.5, '7.5', 7),
  ('sgc-7', 7, '7', 8),
  ('sgc-6.5', 6.5, '6.5', 9),
  ('sgc-6', 6, '6', 10),
  ('sgc-5.5', 5.5, '5.5', 11),
  ('sgc-5', 5, '5', 12),
  ('sgc-4.5', 4.5, '4.5', 13),
  ('sgc-4', 4, '4', 14),
  ('sgc-3.5', 3.5, '3.5', 15),
  ('sgc-3', 3, '3', 16),
  ('sgc-2.5', 2.5, '2.5', 17),
  ('sgc-2', 2, '2', 18),
  ('sgc-1.5', 1.5, '1.5', 19),
  ('sgc-1', 1, '1', 20),
  ('sgc-auth', NULL::numeric, 'Authentic', 21)
) v(code,grade,label,n) WHERE g.code = 'SGC';

INSERT INTO grader(code,name,cert_url,cert_page_url,sort_order) VALUES('CGC','CGC Cards','https://www.cgccards.com/certlookup/{cert}/','https://www.cgccards.com/certlookup/',5);

INSERT INTO grader_grade(grader_id,code,grade,label,sort_order)
SELECT g.id, v.code, v.grade, v.label, v.n FROM grader g, (VALUES
  ('cgc-10-pristine', 10, '10 Pristine', 1),
  ('cgc-10', 10, '10', 2),
  ('cgc-9.5', 9.5, '9.5', 3),
  ('cgc-9', 9, '9', 4),
  ('cgc-8.5', 8.5, '8.5', 5),
  ('cgc-8', 8, '8', 6),
  ('cgc-7.5', 7.5, '7.5', 7),
  ('cgc-7', 7, '7', 8),
  ('cgc-6.5', 6.5, '6.5', 9),
  ('cgc-6', 6, '6', 10),
  ('cgc-5.5', 5.5, '5.5', 11),
  ('cgc-5', 5, '5', 12),
  ('cgc-4.5', 4.5, '4.5', 13),
  ('cgc-4', 4, '4', 14),
  ('cgc-3.5', 3.5, '3.5', 15),
  ('cgc-3', 3, '3', 16),
  ('cgc-2.5', 2.5, '2.5', 17),
  ('cgc-2', 2, '2', 18),
  ('cgc-1.5', 1.5, '1.5', 19),
  ('cgc-1', 1, '1', 20),
  ('cgc-auth', NULL::numeric, 'Authentic', 21),
  ('cgc-altered', NULL::numeric, 'Authentic Altered', 22)
) v(code,grade,label,n) WHERE g.code = 'CGC';

INSERT INTO grader(code,name,cert_url,cert_page_url,sort_order) VALUES('TAG','TAG Grading','https://my.taggrading.com/card/{cert}','https://taggrading.com/pages/cert-search',6);

INSERT INTO grader_grade(grader_id,code,grade,label,sort_order)
SELECT g.id, v.code, v.grade, v.label, v.n FROM grader g, (VALUES
  ('tag-10-pristine', 10, '10 Pristine', 1),
  ('tag-10', 10, '10', 2),
  ('tag-9', 9, '9', 3),
  ('tag-8.5', 8.5, '8.5', 4),
  ('tag-8', 8, '8', 5),
  ('tag-7.5', 7.5, '7.5', 6),
  ('tag-7', 7, '7', 7),
  ('tag-6.5', 6.5, '6.5', 8),
  ('tag-6', 6, '6', 9),
  ('tag-5.5', 5.5, '5.5', 10),
  ('tag-5', 5, '5', 11),
  ('tag-4.5', 4.5, '4.5', 12),
  ('tag-4', 4, '4', 13),
  ('tag-3.5', 3.5, '3.5', 14),
  ('tag-3', 3, '3', 15),
  ('tag-2.5', 2.5, '2.5', 16),
  ('tag-2', 2, '2', 17),
  ('tag-1.5', 1.5, '1.5', 18),
  ('tag-1', 1, '1', 19)
) v(code,grade,label,n) WHERE g.code = 'TAG';
