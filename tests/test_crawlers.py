"""Tes offline untuk orchestrator dan parser kartu. Jalankan: python -m unittest discover tests"""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import dealls_crawler
import job_filters
import karirhub_crawler
import kitalulus_crawler
import multi_job_crawler as multi


def fake_crawler(jobs, error=None):
    class Fake:
        def __init__(self, **kwargs):
            self.error = error

        def crawl(self, **kwargs):
            return jobs

        def save_data(self):
            pass

    return Fake


class OrchestratorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(mock.patch.object(config, "OUTPUT_DIR", tmp.name))
        self.combined = os.path.join(tmp.name, "combined")

    def run_with(self, crawler, platform="glints"):
        events = []
        with mock.patch.dict(multi.PLATFORM_MAP, {platform: crawler}):
            jobs = multi.run_multi_crawler(
                [platform], "x", "y", 1, False,
                progress_callback=lambda name, status, count, msg: events.append((status, count, msg)),
            )
        return jobs, events

    def test_same_day_runs_are_merged(self):
        os.makedirs(self.combined)
        today = multi.datetime.now().strftime("%Y%m%d")
        with open(os.path.join(self.combined, f"all_jobs_{today}_000000.json"), "w") as f:
            json.dump([{"platform": "T", "job_id": "1"}, {"platform": "T", "job_id": "2"}], f)
        jobs, _ = self.run_with(fake_crawler([{"platform": "T", "job_id": "2"}, {"platform": "T", "job_id": "3"}]))
        self.assertEqual(sorted(j["job_id"] for j in jobs), ["1", "2", "3"])

    def test_status_success(self):
        _, events = self.run_with(fake_crawler([{"platform": "T", "job_id": "1"}]))
        self.assertEqual(events[-1][:2], ("success", 1))

    def test_zero_jobs_is_not_reported_as_success(self):
        _, events = self.run_with(fake_crawler([]))
        self.assertEqual(events[-1][0], "empty")

    def test_internal_crawler_error_is_reported(self):
        _, events = self.run_with(fake_crawler([], error="HTTP 403"))
        self.assertEqual(events[-1][0], "error")
        self.assertIn("HTTP 403", events[-1][2])

    def test_disabled_platforms_are_skipped_with_reason(self):
        for name in ("indeed", "kupu"):
            self.assertNotIn(name, multi.PLATFORM_MAP)
            events = []
            multi.run_multi_crawler([name], "x", "y", 1, False, progress_callback=lambda *a: events.append(a))
            self.assertEqual(events[-1][1], "error")
            self.assertIn(config.DISABLED_PLATFORMS[name], events[-1][3])


class ParserTest(unittest.TestCase):
    def test_kitalulus_promoted_card(self):
        job = kitalulus_crawler.parse_card_text(
            "Sales\n\nCV Dainichi Sugar Indonesia\n\nDipromosikan\n\nKota Makassar, Sulawesi Selatan\n\n"
            "Minimal SMA/SMK/Sederajat\n\nRp\xa02.300.000 - Rp\xa03.500.000\n\nHari ini")
        self.assertEqual(job["company"], "CV Dainichi Sugar Indonesia")
        self.assertEqual(job["location"], "Kota Makassar, Sulawesi Selatan")
        self.assertEqual(job["salary"], "Rp 2.300.000 - Rp 3.500.000")
        self.assertEqual(job["posted_text"], "Hari ini")
        self.assertTrue(job["promoted"])

    def test_kitalulus_plain_card(self):
        job = kitalulus_crawler.parse_card_text(
            "Admin\n\nMaharaja Coffee\n\nJakarta Pusat, DKI Jakarta\n\nMinimal S1\n\nDapat Dinegosiasikan\n\n4 Des 2026")
        self.assertEqual(job["location"], "Jakarta Pusat, DKI Jakarta")
        self.assertEqual(job["posted_text"], "4 Des 2026")
        self.assertFalse(job["promoted"])

    def test_dealls_card(self):
        job = dealls_crawler.parse_card_text(
            "Business & System Analyst Supervisor\nJosephine Anni\nPenuh waktu\nOn-site • Jakarta Barat\n"
            "Min. 3-5 Years Experience\nRp10.000.000 – 13.000.000")
        self.assertEqual(job["company"], "Josephine Anni")
        self.assertEqual(job["location"], "On-site • Jakarta Barat")
        self.assertEqual(job["salary"], "Rp10.000.000 – 13.000.000")

    def test_karirhub_card(self):
        job = karirhub_crawler.parse_card(
            "/lowongan-dalam-negeri/lowongan/staf-kantor-01a2", "Staf Kantor",
            "sekitar 5 jam yang lalu\nStaf Kantor\n\nPT Berkah Mas Mandiri\n\nKisaran Gaji\nRp 2 jt-Rp 4 jt\nLamar sebelum 18 Mar 2027")
        self.assertEqual(job["company"], "PT Berkah Mas Mandiri")
        self.assertEqual(job["salary"], "Rp 2 jt-Rp 4 jt")
        self.assertEqual(job["posted_text"], "sekitar 5 jam yang lalu")
        self.assertEqual(job["job_id"], "staf-kantor-01a2")

    def test_filters(self):
        self.assertTrue(job_filters.title_matches("Senior Business System Analyst", "Business Analyst"))
        self.assertFalse(job_filters.title_matches("Sales Counter", "Business Analyst"))
        self.assertTrue(job_filters.location_matches("Jakarta Barat, DKI Jakarta", "Jakarta"))
        self.assertFalse(job_filters.location_matches("Bandung, Jawa Barat", "Jakarta"))
        self.assertTrue(job_filters.location_matches("Bandung, Jawa Barat", "Indonesia"))


if __name__ == "__main__":
    unittest.main()
