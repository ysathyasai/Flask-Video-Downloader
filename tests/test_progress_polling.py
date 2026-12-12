from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).with_name("progress_polling_fixture.cjs")


@unittest.skipUnless(shutil.which("node"), "Node.js is required for progress-script tests")
class ProgressPolling(unittest.TestCase):
    def scenario(self, name):
        # Run the page's actual embedded script against fake DOM, clock and fetch.
        result = subprocess.run(
            ["node", str(FIXTURE), name], cwd=ROOT, capture_output=True, text=True, timeout=8,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_polling_never_overlaps_and_stops_after_completion(self):
        self.scenario("serializedPolling")

    def test_polling_times_out_stalled_requests_and_retries(self):
        self.scenario("recoversAfterTimeout")

    def test_polling_retries_non_success_http_responses(self):
        self.scenario("ignoresUnsuccessfulSnapshot")

    def test_pending_and_failed_results_hide_output_links_in_ui(self):
        self.scenario("unavailableOutputNeverAppears")

    def test_one_published_result_has_only_one_download_link(self):
        self.scenario("singleOutputHasOneLink")

    def test_multiple_published_results_have_distinct_links(self):
        self.scenario("multipleOutputsHaveDistinctLinks")

    def test_audio_does_not_display_video_resolution(self):
        self.scenario("audioDoesNotDisplayVideoResolution")

    def test_video_quality_distinguishes_maximum_and_automatic(self):
        self.scenario("videoQualityDistinguishesMaximumAndAutomatic")

    def test_accessible_progress_value_and_nonrepeating_completion_status(self):
        self.scenario("progressSemanticsDoNotAnnounceEveryPoll")

    def test_failed_download_updates_live_summary_and_detailed_error(self):
        self.scenario("failureSummaryChangesOnceAndPreservesErrorDetail")

    def test_repeated_connection_failures_back_off_and_recover(self):
        self.scenario("repeatedFailuresBackOffAndRecover")

    def test_connection_retry_delay_is_capped_without_repeated_announcements(self):
        self.scenario("repeatedFailuresCapDelayAndDoNotRewriteSummary")
