// node --experimental-strip-types --test tests/savedOffers.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { groupJobs, savedOffersBySite } from "../src/offers.ts";

const france = "https://fr.linkedin.com/jobs/";
const maroc = "https://ma.linkedin.com/jobs/";
const job = (url, published, score = 0.5) => ({
  url, published, score, title: url, company: "Entreprise", location: "Paris",
});

test("Dix annonces par site, par date puis par score, sans doublon dans le catalogue", () => {
  const dates = Array.from({ length: 11 }, (_, i) => String(i + 1).padStart(2, "0") + "/01/2026");
  const matches = groupJobs([
    job(maroc + "1", "12/02/2026"),
    job(france + "old", "31/12/2025", 1),
    ...dates.map(date => job(france + date, date)),
    job(france + "top", "11/01/2026", 0.8),
    job(france + "top?trk=copy", "11/01/2026"),
  ]);
  const { sections, remaining, savedCount } = savedOffersBySite(matches, [france], false);
  assert.equal(savedCount, 10);
  assert.equal(sections[0].jobs[0].url, france + "top");
  assert.equal(sections[0].jobs.at(-1).published, "03/01/2026");
  assert.equal(new Set([...sections[0].jobs, ...remaining]).size, matches.length);
  assert.equal(remaining.length, matches.length - 10);
  assert.deepEqual(savedOffersBySite(matches, [france], true).remaining.map(j => j.url), [maroc + "1"]);
  assert.deepEqual(savedOffersBySite(matches, [], true).remaining, matches);
});

test("Sources multiples, dates absentes et sites sans offre", () => {
  const linked = { ...job(maroc + "1", "20/11/2026"), sources: [france + "2"] };
  const undated = { ...job("https://example.org/3", "", 1), origins: [france] };
  const other = job(maroc + "4", "31/02/2026");
  const { sections, remaining } = savedOffersBySite([undated, linked, other],
    [france, maroc, "https://example.net"], false);
  assert.deepEqual(sections.map(section => section.jobs), [[linked, undated], [other], []]);
  assert.deepEqual(remaining, []);
});
